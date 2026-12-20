"""Run a suite: models x toolsets(+versions) x frozen instances x repeats. Resumable: finished runs are skipped."""

from __future__ import annotations

import json
import os
import random
import shutil
import time
from pathlib import Path

from . import agent, check, env, tasks


# a session that ended on a failed API call is run again after these pauses, then left unscored
API_RETRY_WAITS = [60, 300, 900]
# a session that began without its MCP server measured the agent alone: it is run again after these pauses, then left unscored
MCP_RETRY_WAITS = [30, 120]
# a server that stays down for this many sessions in a row stops the slot: the rest of its runs would be wasted
MCP_DOWN_LIMIT = 3


def _stand_error(meta: dict) -> tuple[str, str, list[int]] | None:
    """A session that says nothing about the toolset: (what, detail, pauses before the next attempts)."""
    if meta.get("api_error"):
        return "API error", str(meta["api_error"]), API_RETRY_WAITS
    if meta.get("mcp_not_connected"):
        return "MCP server not connected", ", ".join(meta["mcp_not_connected"]), MCP_RETRY_WAITS
    return None


def expand_suite(suite: dict) -> list[dict]:
    """Toolset entries: {toolset: regsorm, version: "1.19.15"} or {toolset: baseline}."""
    out = []
    for ts in suite["toolsets"]:
        ts = ts if isinstance(ts, dict) else {"toolset": ts}
        out.append({"toolset": ts["toolset"], "version": str(ts.get("version", "")) or None})
    return out


def slot_name(ts: dict) -> str:
    return ts["toolset"] + (f'-{ts["version"]}' if ts["version"] else "")


def _size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.exists() else 0


def _receipt_next(r) -> tuple[str, dict] | None:
    """The follow-up call of a "still working" receipt: in the text ("Call <tool> with {...}") or, in unica 0.17, in
    the structured result (`data.task.status` queued/working and a `next` call)."""
    import re
    if m := re.search(r"Call (\S+) with (\{.*?\})", r.text or ""):
        return m.group(1), json.loads(m.group(2))
    st = r.structured or {}
    task = (st.get("data") or {}).get("task") or {}
    if task.get("status") in ("queued", "working", "running") and st.get("next"):
        return st["next"][0]["tool"], st["next"][0].get("args", {})
    return None


def _warmup(s) -> float:
    """Start the server once and repeat one tool call until it succeeds: some servers (feenlace) finish the index
    only in server mode, and a session shorter than that build would never see a ready index."""
    import time
    from .mcp_client import StdioClient
    import re
    w, e = s.warmup_spec(), s.client_entry()
    c = StdioClient(e["command"], cwd=e["cwd"], env=e["env"])
    t0 = time.time()
    deadline = t0 + w.get("timeout", 900)

    def call(tool: str, args: dict):
        # a call that times out or gets a JSON-RPC error is a failed attempt, never a ready server
        return c.call(tool, args, timeout=max(1.0, min(600.0, deadline - time.time())))

    try:
        c.initialize()
        c.list_tools()
        while time.time() < deadline:
            r = call(w["tool"], w.get("args", {}))
            # a server may answer with a receipt "still working, call <tool> with {...}" and finish in the background
            while r.ok and (nxt := _receipt_next(r)) and time.time() < deadline:
                r = call(nxt[0], {**nxt[1], **w.get("poll_args", {})})
            if r.ok and not _receipt_next(r):
                return time.time() - t0
            if c.proc.poll() is not None:
                raise RuntimeError(f"{s.id}: server exited during the warm-up (code {c.proc.returncode})")
            time.sleep(w.get("retry_s", 1))
        raise RuntimeError(f"{s.id}: warm-up call never succeeded")
    finally:
        c.close()


def _sub_llm_usage(spec: dict, since: str, until: str) -> dict:
    """Calls a server made to a second model through a local gateway during one session (OmniRoute call log)."""
    import sqlite3
    db = Path(os.path.expanduser(spec["log"]))
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        row = con.execute("select count(*), coalesce(sum(tokens_in),0), coalesce(sum(tokens_out),0), "
                          "coalesce(sum(tokens_cache_read),0) from call_logs where timestamp >= ? and timestamp <= ? "
                          "and requested_model like ?", (since, until, f"%{spec['model_like']}%")).fetchone()
    finally:
        con.close()
    return {"sub_llm_calls": row[0], "sub_llm_in": row[1], "sub_llm_out": row[2], "sub_llm_cache_read": row[3]}


def prepare_workspace(s, log) -> None:
    """Files a server cannot take (``ws_drop``) and stand workarounds (``ws_edit``, line deletions), for the whole
    server or for one version; each lands in a commit of its own in the variant's workspace."""
    drop = (s.m.get("ws_drop") or []) + (s.v.get("ws_drop") or [])
    if drop and env.drop_from_workspace(s.ws, drop):
        log(f"{s.id} {s.version}: dropped from the workspace: {', '.join(drop)}")
    edits = s.v.get("ws_edit") or []
    if edits and env.edit_workspace(s.ws, edits):
        log(f"{s.id} {s.version}: workspace edited: {', '.join(e['path'] for e in edits)}")


def ensure_index(s, mask: str, log, results: Path | None = None) -> None:
    """Build the server's index (and warm it up) once per workspace; later calls only warm a cold analyzer up."""
    sid, ver = s.id, s.version
    if (s.m.get("index") or s.warmup_spec()) and not (s.home / "index.done").exists():
        secs = (s.index(mask) or 0) if s.m.get("index") else 0
        if s.warmup_spec():
            secs += _warmup(s)
        size = sum(_size(s.ws / d) for d in s.m.get("ignore_in_ws", [])) + _size(s.home)
        info = {"seconds": round(secs, 1), "bytes": size, "mask": mask}
        (s.home / "index.done").write_text(json.dumps(info), encoding="utf-8")
        if results is not None:
            (results / f"index-{sid}-{ver}.json").write_text(json.dumps(info), encoding="utf-8")
        log(f"{sid} {ver}: index {secs:.0f} s, {size / 2**20:.0f} MiB")
    elif s.warmup_spec():
        # the bench stops a server's daemon after each series, and its analyzer goes cold with it: warm up again,
        # or the first sessions of the next slot meet a cold provider ("search provider failed")
        log(f"{sid} {ver}: warm-up {_warmup(s):.0f} s")


def prepare(ts: dict, config_id: str, mask: str, log, results: Path | None = None) -> tuple[dict, list, Path]:
    """Start what the toolset needs; return (mcp servers for the agent, Server objects to stop, workspace)."""
    tset = env.manifest("toolsets", ts["toolset"])
    servers, live = {}, []
    if tset.get("skillset"):
        from .fetch import install_skillset
        ws = env.workspace(config_id, slot_name(ts), ignore=[".claude/"])  # git clean between sessions keeps it
        log(f"skills {ts['version']}: {', '.join(install_skillset(ts['version'], ws))}")
        return servers, live, ws
    if not tset["servers"]:
        ws = env.workspace(config_id, "baseline")
        return servers, live, ws
    for sid in tset["servers"]:
        from .fetch import verify
        verify(sid, ts["version"])  # a release whose sha256 does not match is never started
        s = env.Server(sid, ts["version"], config_id)
        if s.v.get("agent"):
            from .fetch import fetch_agent
            fetch_agent(sid, ts["version"])  # a plugin may also start the server: needed before the warm-up
        s.load_secrets()
        # an agent's edit left by an interrupted series goes before the workspace commits, the index and the daemon:
        # the slot's own reset comes after the warm-up, and a server that fingerprints mtimes would rebuild then
        env.reset(s.ws, s.m.get("ignore_in_ws", []), code=s.src)
        prepare_workspace(s, log)
        fixed = env.restore_mtimes(s.src, Path(env.config_paths(config_id)[s.m.get("source", "xml")]))
        if fixed:
            log(f"{sid} {ts['version']}: restored mtime of {fixed} files")
        # a process the server cannot start without (unica's daemon owner) goes up before the warm-up session
        early = (s.v.get("daemon", s.m.get("daemon")) or {}).get("before_warmup")
        if early:
            s.start_daemon(mask)
        try:
            ensure_index(s, mask, log, results)
        except BaseException:
            if early:
                s.stop_daemon()
                s.stop_spawned()
            raise
        if not early:
            s.start_daemon(mask)
        servers[sid] = s.mcp_entry()
        live.append(s)
    return servers, live, live[0].ws


def agent_setup(live: list) -> dict:
    """What the servers' READMEs ask to add to the agent, as session-scoped client flags: a plugin directory, rules
    the README says to paste into CLAUDE.md (sent as an appended system prompt: the bench switches CLAUDE.md files
    off), hooks (a settings file). Nothing is written to the user's own client configuration."""
    from .fetch import fetch_agent
    plugins, rules, hooks, out_skills = [], [], {}, False
    for s in live:
        spec = s.v.get("agent")
        if not spec:
            continue
        fetch_agent(s.id, s.version)
        for name, text in (spec.get("config") or {}).items():
            p = Path(s.fmt(name))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(s.fmt(text), encoding="utf-8")
        # files the README says to put into the project (skills, rule packs): copied into the workspace and excluded
        # from git there, so resets keep them and the agent's diff does not show them
        for src, rel in (spec.get("ws_files") or {}).items():
            src, dest = Path(s.fmt(src)), s.ws / rel
            if src.is_dir():
                shutil.copytree(src, dest, dirs_exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)
            excl = s.ws / ".git" / "info" / "exclude"
            lines = excl.read_text(encoding="utf-8").splitlines() if excl.exists() else []
            if f"/{rel}" not in lines:
                excl.parent.mkdir(parents=True, exist_ok=True)
                excl.write_text("\n".join(lines + [f"/{rel}"]) + "\n", encoding="utf-8")
        if spec.get("skills"):
            out_skills = True
        if spec.get("plugin"):
            plugins.append(s.fmt(spec["plugin"]))
        if spec.get("rules"):
            rules.append(Path(s.fmt(spec["rules"])).read_text(encoding="utf-8"))
        for event, entries in (spec.get("hooks") or {}).items():
            hooks.setdefault(event, []).extend(json.loads(s.fmt(json.dumps(entries, ensure_ascii=False))))
    out: dict = {}
    if out_skills:
        out["skills"] = True
    if plugins:
        out["plugins"] = plugins
    home = live[0].home if live else None
    if rules:
        (home / "agent-rules.md").write_text("\n\n".join(rules), encoding="utf-8")
        out["rules_file"] = str(home / "agent-rules.md")
    if hooks:
        (home / "agent-settings.json").write_text(json.dumps({"hooks": hooks}, ensure_ascii=False, indent=1), encoding="utf-8")
        out["settings_file"] = str(home / "agent-settings.json")
    return out


def run_suite(suite_path: Path, only_toolset: str | None = None, dry_run: bool = False, limit: int | None = None,
              only_task: str | None = None, mask: str | None = None, interleave: bool = False) -> None:
    """Sessions slot by slot (one server version at a time), or with ``interleave`` all slots of a model at once:
    every slot's server is started first, then each (instance, repeat) round runs once on every slot, the slot order
    shuffled per round. A drift during the series (API latency, a neighbour's load, the time of day) then falls on all
    variants alike instead of on whichever slot happened to run at that hour."""
    suite = env.load_yaml(suite_path)
    mach = env.machine()
    config_id = suite["config"]
    names = suite["frozen"] if isinstance(suite["frozen"], list) else [suite["frozen"]]
    instances = [i for n in names for i in tasks.load_frozen(Path(mach["work"]) / "frozen" / n)]
    if suite.get("blocks"):
        instances = [i for i in instances if i["block"] in suite["blocks"]]
    if suite.get("skip_tasks"):   # a task the pilot showed to measure nothing (e.g. the agent never searches)
        instances = [i for i in instances if i["task"] not in suite["skip_tasks"]]
    if suite.get("instances"):    # a hand-picked subset, e.g. the instances a pilot showed to separate the variants
        missing = sorted(set(suite["instances"]) - {i["instance"] for i in instances})
        if missing:   # a renamed or re-frozen instance must not silently drop out of the series
            raise SystemExit(f"{suite['id']}: instances not in the frozen set: {', '.join(missing)}")
        instances = [i for i in instances if i["instance"] in suite["instances"]]
    results = Path(mach["results"]) / suite["id"]
    results.mkdir(parents=True, exist_ok=True)
    logf = results / "run.log"

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with open(logf, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    mask = mask or mach["affinity"]["timing"]  # indexing time and server speed are measured: fixed P-cores
    for model_id in suite["models"]:
        model = env.manifest("models", model_id)
        plans = []
        for ts in expand_suite(suite):
            if only_toolset and slot_name(ts) != only_toolset:
                continue
            todo = []
            for inst in instances:
                for rep in range(1, suite["repeats"] + 1):
                    out = results / model_id / slot_name(ts) / inst["instance"].replace("#", "__") / f"run{rep}"
                    if not (out / "score.json").exists():
                        todo.append((inst, rep, out))
            if not todo:
                continue
            random.Random(suite.get("seed", 0)).shuffle(todo)
            if only_task:
                todo = [x for x in todo if x[0]["task"] == only_task]
            if limit:
                todo = todo[:limit]
            log(f"{model_id} / {slot_name(ts)}: {len(todo)} sessions")
            plans.append((ts, todo))
        if dry_run or not plans:
            continue
        need_ib = any(x[0]["check"]["type"] == "query-result" for _, todo in plans for x in todo)
        if interleave:
            _run_interleaved(plans, model_id, model, config_id, mask, mach, results, log, need_ib,
                             random.Random(suite.get("seed", 0) + 1))
        else:
            for ts, todo in plans:
                slot = _Slot(ts, config_id, mask, log, results)
                ib = _open_ib(config_id) if any(x[0]["check"]["type"] == "query-result" for x in todo) else None
                try:
                    for inst, rep, out in todo:
                        _wait_pause(mach)
                        _session(slot, inst, rep, out, model_id, model, mask, ib, log)
                finally:
                    if ib is not None:
                        ib.__exit__(None, None, None)
                    slot.stop()


class _Slot:
    """One prepared toolset: its servers running, its workspace, the agent setup its README asks for."""

    def __init__(self, ts: dict, config_id: str, mask: str, log, results: Path):
        self.ts, self.name = ts, slot_name(ts)
        self.tset = env.manifest("toolsets", ts["toolset"])
        self.servers, self.live, self.ws = prepare(ts, config_id, mask, log, results)
        self.setup = agent_setup(self.live)
        if self.setup:
            log(f"{self.name}: agent setup from README: {', '.join(sorted(self.setup))}")
        self.keep = [x for s in self.live for x in s.m.get("ignore_in_ws", [])]
        self.src = Path(env.config_paths(config_id)[self.live[0].m.get("source", "xml") if self.live else "xml"])
        self.code = self.live[0].src if self.live else self.ws   # the sources root inside the workspace
        self.down = 0  # sessions in a row left unscored because the server was not connected
        # secrets of this slot's servers: given to this slot's agent client only, dropped when the slot stops
        self.secrets = {k: v for s in self.live for k, v in s.secrets.items()}
        self.reset()   # an interrupted series may have left an agent's edit in the workspace

    def reset(self) -> None:
        touched = env.reset(self.ws, self.keep, self.src, self.code)
        for s in self.live:
            s.after_reset(touched)

    def stop(self) -> None:
        for s in self.live:
            s.stop_daemon()
            s.stop_spawned()
            s.secrets.clear()
        self.secrets.clear()


def _open_ib(config_id: str):
    from .infobase import Infobase
    return Infobase(config_id).__enter__()


def _wait_pause(mach: dict) -> None:
    # <work>/pause.flag holds the runner between sessions (another measurement needs a quiet machine)
    while (Path(mach["work"]) / "pause.flag").exists():
        time.sleep(30)


def _run_interleaved(plans, model_id, model, config_id, mask, mach, results, log, need_ib, rng) -> None:
    slots, ib = [], None
    try:
        for ts, _ in plans:
            slots.append(_Slot(ts, config_id, mask, log, results))
        ib = _open_ib(config_id) if need_ib else None
        # a round = one (instance, repeat); every slot that still needs it runs it once, in a shuffled order
        todo = {slot.name: {(x[0]["instance"], x[1]): x for x in t} for slot, (_, t) in zip(slots, plans)}
        rounds = list(dict.fromkeys(k for _, t in plans for k in ((x[0]["instance"], x[1]) for x in t)))
        rng.shuffle(rounds)
        log(f"{model_id}: interleaved, {len(slots)} slots, {len(rounds)} rounds")
        for key in rounds:
            order = [s for s in slots if key in todo[s.name]]
            rng.shuffle(order)
            for slot in order:
                _wait_pause(mach)
                inst, rep, out = todo[slot.name][key]
                _session(slot, inst, rep, out, model_id, model, mask, ib, log)
    finally:
        if ib is not None:
            ib.__exit__(None, None, None)
        for slot in slots:
            slot.stop()


def _session(slot: _Slot, inst: dict, rep: int, out: Path, model_id: str, model: dict, mask: str, ib, log) -> None:
    ts, tset, ws = slot.ts, slot.tset, slot.ws
    access = inst.get("access", "read")
    builtins = tset["builtins"]["write" if access == "write" else "read"]
    attempt = 0
    while True:
        attempt += 1
        t_from = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
        meta = agent.run_session(inst["prompt"], model["model"], slot.servers, builtins, ws, out,
                                 int(inst["budget"]["minutes"] * 60), tset.get("slash_commands", False),
                                 slot.setup, extra_env=slot.secrets)
        err = _stand_error(meta)
        if not err:
            break
        if access == "write":
            slot.reset()
        what, detail, waits = err
        if attempt > len(waits):
            break
        log(f"  {slot.name} {inst['instance']} run{rep}: {what} ({detail}), attempt {attempt}, "
            f"retry in {waits[attempt - 1]} s")
        time.sleep(waits[attempt - 1])
    if err:
        # no score.json: the next run of the suite picks the session up again
        log(f"  {slot.name} {inst['instance']} run{rep}: {what} ({detail}) after {attempt} attempts, left unscored")
        slot.down = slot.down + 1 if what.startswith("MCP") else 0
        if slot.down >= MCP_DOWN_LIMIT:
            raise RuntimeError(f"{slot.name}: MCP server not connected in {slot.down} sessions in a row, slot stopped")
        return
    slot.down = 0
    t_to = time.strftime("%Y-%m-%dT%H:%M:%S.999Z", time.gmtime(time.time() + 5))
    try:
        sc = check.score(inst, meta.get("answer", ""), slot.code, ib)
        for s in slot.live:
            if s.v.get("sub_llm"):
                sc.update(_sub_llm_usage(s.v["sub_llm"], t_from, t_to))
        sc.update({"instance": inst["instance"], "task": inst["task"], "block": inst["block"],
                   "hard_class": inst["hard_class"], "toolset": ts["toolset"], "version": ts["version"],
                   "model": model_id, "run": rep, "mask": mask})
        if access == "write":
            (out / "diff.patch").write_text(env.diff(ws), encoding="utf-8")
    finally:
        if access == "write":   # the next session must not see this agent's edit, whatever the check did
            slot.reset()
    (out / "score.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"  {slot.name} {inst['instance']} run{rep}: passed={sc['passed']} r={sc.get('recall')} "
        f"p={sc.get('precision')} {sc.get('reason', '')} "
        f"{meta['wall_s']} s, calls={meta['tool_calls']}, out_tok={meta['output_tokens']}")
