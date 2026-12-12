"""Run a suite: models x toolsets(+versions) x frozen instances x repeats. Resumable: finished runs are skipped."""

from __future__ import annotations

import json
import random
import time
from pathlib import Path

from . import agent, check, env, tasks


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


def _warmup(s) -> float:
    """Start the server once and repeat one tool call until it succeeds: some servers (feenlace) finish the index
    only in server mode, and a session shorter than that build would never see a ready index."""
    import time
    from .mcp_client import StdioClient
    w, e = s.m["warmup"], s.mcp_entry()
    c = StdioClient(e["command"], cwd=e["cwd"], env=e["env"])
    t0 = time.time()
    try:
        c.initialize()
        c.list_tools()
        while time.time() - t0 < w.get("timeout", 900):
            if not c.call(w["tool"], w.get("args", {}), timeout=600).is_error:
                return time.time() - t0
            time.sleep(1)
        raise RuntimeError(f"{s.id}: warm-up call never succeeded")
    finally:
        c.close()


def prepare(ts: dict, config_id: str, mask: str, log, results: Path | None = None) -> tuple[dict, list, Path]:
    """Start what the toolset needs; return (mcp servers for the agent, Server objects to stop, workspace)."""
    tset = env.manifest("toolsets", ts["toolset"])
    servers, live = {}, []
    if not tset["servers"]:
        ws = env.workspace(config_id, "baseline")
        return servers, live, ws
    for sid in tset["servers"]:
        from .fetch import verify
        verify(sid, ts["version"])  # a release whose sha256 does not match is never started
        s = env.Server(sid, ts["version"], config_id)
        fixed = env.restore_mtimes(s.ws, Path(env.config_paths(config_id)[s.m.get("source", "xml")]))
        if fixed:
            log(f"{sid} {ts['version']}: restored mtime of {fixed} files")
        if s.m.get("index") and not (s.home / "index.done").exists():
            secs = s.index(mask)
            if s.m.get("warmup"):
                secs += _warmup(s)
            size = sum(_size(s.ws / d) for d in s.m.get("ignore_in_ws", [])) + _size(s.home)
            info = {"seconds": round(secs, 1), "bytes": size, "mask": mask}
            (s.home / "index.done").write_text(json.dumps(info), encoding="utf-8")
            if results is not None:
                (results / f"index-{sid}-{ts['version']}.json").write_text(json.dumps(info), encoding="utf-8")
            log(f"{sid} {ts['version']}: index {secs:.0f} s, {size / 2**20:.0f} MiB")
        s.start_daemon(mask)
        servers[sid] = s.mcp_entry()
        live.append(s)
    return servers, live, live[0].ws


def run_suite(suite_path: Path, only_toolset: str | None = None, dry_run: bool = False, limit: int | None = None,
              only_task: str | None = None) -> None:
    suite = env.load_yaml(suite_path)
    mach = env.machine()
    config_id = suite["config"]
    frozen = Path(mach["work"]) / "frozen" / suite["frozen"]
    instances = tasks.load_frozen(frozen)
    if suite.get("blocks"):
        instances = [i for i in instances if i["block"] in suite["blocks"]]
    results = Path(mach["results"]) / suite["id"]
    results.mkdir(parents=True, exist_ok=True)
    logf = results / "run.log"

    def log(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        with open(logf, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    mask = mach["affinity"]["timing"]  # indexing time and server speed are measured: fixed P-cores
    for model_id in suite["models"]:
        model = env.manifest("models", model_id)
        for ts in expand_suite(suite):
            if only_toolset and slot_name(ts) != only_toolset:
                continue
            tset = env.manifest("toolsets", ts["toolset"])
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
            if dry_run:
                continue
            servers, live, ws = prepare(ts, config_id, mask, log, results)
            keep = [x for s in live for x in s.m.get("ignore_in_ws", [])]
            src = Path(env.config_paths(config_id)[live[0].m.get("source", "xml") if live else "xml"])
            ib = None
            if any(x[0]["check"]["type"] == "query-result" for x in todo):
                from .infobase import Infobase
                ib = Infobase(config_id).__enter__()
            try:
                for inst, rep, out in todo:
                    access = inst.get("access", "read")
                    builtins = tset["builtins"]["write" if access == "write" else "read"]
                    meta = agent.run_session(inst["prompt"], model["model"], servers, builtins, ws, out,
                                             int(inst["budget"]["minutes"] * 60))
                    sc = check.score(inst, meta.get("answer", ""), ws, ib)
                    sc.update({"instance": inst["instance"], "task": inst["task"], "block": inst["block"],
                               "hard_class": inst["hard_class"], "toolset": ts["toolset"], "version": ts["version"],
                               "model": model_id, "run": rep})
                    if access == "write":
                        (out / "diff.patch").write_text(env.diff(ws), encoding="utf-8")
                        env.reset(ws, keep, src)
                    (out / "score.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
                    log(f"  {inst['instance']} run{rep}: passed={sc['passed']} r={sc.get('recall')} p={sc.get('precision')} {sc.get('reason', '')} "
                        f"{meta['wall_s']} s, calls={meta['tool_calls']}, out_tok={meta['output_tokens']}")
            finally:
                if ib is not None:
                    ib.__exit__(None, None, None)
                for s in live:
                    s.stop_daemon()
