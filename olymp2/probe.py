"""The read and search operations of METHODOLOGY.md, asked of one MCP directly.

    python olymp2/probe.py <server> --variant main|ext --out runs/<server>.json [--rounds 2] [--ops O1.1 O2.1] [--ids id ...]
                      [--per-op N] [--modes 0 F] [--questions questions.json] [--dump DIR]
--questions: the question file. --dump: another workspace for the server instead of the bench's one, with --version and --config
(keys of servers/<server>/server.yaml and of configs/) instead of --variant, laid out as the
server's own (unica: sources in <DIR>/src/cf). It gets a home of its own (<home>-dump-<hash>), so the caches and the
daemon.toml of the usual run stay untouched; the index is built there once, before the first question.
code-index-mcp keeps its index inside the dump: <DIR>/.code-index.
--variant main|ext: the workspaces and indexes of build_index.py (its configuration id, server versions and layouts); with
ext give --ext NAME, the name of the extension: the adapters then ask both parts and tell the source of every item.
server: regsorm (code-index-mcp) | rlm (rlm-tools-bsl) | feenlace (mcp-1c) | unica | edt (EDT-MCP in an EDT that is already
running: --url http://127.0.0.1:8790/mcp --project P [--ext-project E]; this script neither starts nor stops EDT) |
bslan (bsl-analyzer: --dump DIR with the main dump in DIR/src/cf, the extension NAME of --ext in DIR/src/cfe/NAME and
DIR/bsl-analyzer.toml as adapters_bslan.project_file() gives it; it is not in the bench: the path of its program is in the
variable BSL_ANALYZER, its cache in <work>/homes/olymp2/bslan-<hash>)

Adapters live in adapters_<server>.py: ADAPTERS = {op: [variant, ...]}, a variant is a dict
    mode   "0" (no narrowing parameters) or "F" (with them)
    tool   tool name;  args(v, ctx) -> dict;  norm(text, structured, v, ctx) -> canonical answer (see scoring.py)
  or
    run(call, v, ctx) -> canonical answer, for adapters that need several calls; call(tool, args) -> (ok, text, structured)
    note   optional: what the variant does / why it differs
    needs  optional: a key of ctx the variant cannot do without; it is skipped when the run has none
ctx: {"server", "ws" (workspace = the dump the MCP indexed), "rlm_session", "rlm_session_ext" (rlm only), "ext_name",
"project", "ext_project" (edt only), "call_ext" (feenlace with --ext: call() of a second process on <ws>/cfe/<Name>)}.
Each row: timing of the whole variant (all its calls), reply size, canonical answer, score against the truth.
"""
import argparse, contextlib, copy, hashlib, importlib, json, os, re, sys, time, tomllib, traceback
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import wire as hp                    # puts the bench on the path; paging of unica
from bench import env
from bench.mcp_client import HttpClient, StdioClient
import scoring as w



def use_dump(s, dump):
    """point a bench Server at another workspace, with a home of its own"""
    ws = Path(dump).resolve(); sub = s.src.relative_to(s.ws)
    if not (ws / sub).is_dir():
        raise SystemExit(f"--dump {ws}: no sources in {ws / sub}")
    if s.xml_src == s.src:
        s.xml_src = ws / sub
    s.ws, s.src = ws, ws / sub
    s.home = s.home.with_name(f"{s.home.name}-dump-{hashlib.sha1(str(ws).casefold().encode('utf-8')).hexdigest()[:8]}")
    s.home.mkdir(parents=True, exist_ok=True)


def index_once(s, mask):
    done = s.home / "probe-indexed"
    if not done.exists():
        print(f"index of {s.ws} -> {s.home}", flush=True)
        s.index(mask); done.write_text(str(s.ws), encoding="utf-8")


BSLAN = os.environ.get("BSL_ANALYZER", "bsl-analyzer-app-windows-amd64.exe")     # 0.4.10 in the published run


def bslan_server(dump, ext, project_file):
    """-> (workspace, command, env). The project file is compared, not written: the dump may be somebody's"""
    ws = Path(dump).resolve(); toml = ws / "bsl-analyzer.toml"; want = project_file(ext)
    for d in ["src/cf"] + ([f"src/cfe/{ext}"] if ext else []):
        if not (ws / d / "Configuration.xml").is_file():
            raise SystemExit(f"--dump {ws}: no {d}/Configuration.xml")
    if not toml.is_file() or tomllib.loads(toml.read_text(encoding="utf-8-sig")).get("source") != tomllib.loads(want)["source"]:
        raise SystemExit(f"{toml} must have this part:\n{want}")
    home = Path(env.machine()["work"]) / "homes" / "olymp2" / f"bslan-{hashlib.sha1(str(ws).casefold().encode('utf-8')).hexdigest()[:8]}"
    home.mkdir(parents=True, exist_ok=True)
    return ws, [BSLAN, "mcp", "serve", "--profile", "workspace", "--mode", "stdio", "--source-dir", str(ws),
                "--enable-tool", "references"], {**os.environ, "BSL_CACHE_DIR": str(home)}


def bslan_wait(c, ready, is_ready, limit=3600, step=1):
    """until every status is final in one pass; a build that failed or did not end stops the run"""
    t0 = time.monotonic()
    while True:
        sts = [c.call(tool, args, timeout=300).structured or {} for tool, args in ready]
        if all(is_ready(s) for s in sts):
            print(f"index ready in {time.monotonic() - t0:.0f} s, unread files: {[s.get('unread_files', 0) for s in sts]}", flush=True)
            return
        bad = [s for s in sts if s.get("state") == "failed"]
        if bad or time.monotonic() - t0 > limit:
            raise SystemExit(f"the index is not ready: {json.dumps(bad or sts, ensure_ascii=False)[:1500]}")
        time.sleep(step)


def ext_server(s, ext):
    """the bench Server of the extension's own dump: the same exe, flags and environment, <ws>/cfe/<Name> and <home>-ext instead of
    the workspace and the home. Whether both reached the command is checked, the values are not printed (they may hold secrets)"""
    x = copy.copy(s)
    x.ws = x.src = x.xml_src = s.ws / "cfe" / ext
    if not (x.ws / "Configuration.xml").is_file():
        raise SystemExit(f"no extension dump in {x.ws}")
    x.home = s.home.with_name(s.home.name + "-ext"); x.daemon = None
    e = x.client_entry(); low = lambda p: str(p).replace("\\", "/").casefold()
    text = low("\n".join([*e["command"], e["cwd"] or "", *map(str, (e["env"] or {}).values())]))
    if low(x.ws) not in text or low(x.home) not in text:
        raise SystemExit("the command of the second server does not take the workspace and the home of the extension")
    rest = text.replace(low(x.ws), "").replace(low(x.home), "")
    if low(s.ws) in rest or low(s.home) in rest:
        raise SystemExit("the command of the second server still names the workspace or the home of the first one")
    x.home.mkdir(parents=True, exist_ok=True)
    return x


@contextlib.contextmanager
def ext_client(s, ext, limit=900):
    """a second process on the extension alone, its index built and answering before the first question"""
    x = ext_server(s, ext)
    if x.m.get("index"):
        index_once(x, hp.MASK)
    try:
        x.start_daemon(hp.MASK); e = x.client_entry()
        with StdioClient(e["command"], cwd=e["cwd"], env=e["env"]) as c:
            c.initialize(); t0 = time.monotonic()
            for tool, args in (("search_code", {"query": "=", "mode": "exact", "limit": 1}), ("metadata_summary", {"kind": "configuration"})):
                while not c.call(tool, args, timeout=300).ok:
                    if time.monotonic() - t0 > limit:
                        raise SystemExit(f"the second server is not ready: {tool} on {x.ws}")
                    time.sleep(1)
            print(f"second server: {x.ws} -> {x.home}, ready in {time.monotonic() - t0:.1f} s", flush=True)
            yield c
    finally:
        x.stop_daemon(); x.stop_spawned()


def make_call(c, server, log, to=None):
    def call(tool, args, timeout=900):
        t0 = time.perf_counter()
        r, text, pages = hp.call_paged(c, server, tool, args)
        ms = (time.perf_counter() - t0) * 1000
        if server == "bslan" and not r.ok and not text:     # its refusals are JSON-RPC errors, the client keeps them apart
            text = "timeout" if r.timed_out else str(r.protocol_error or "")
        log.append({"tool": tool, "ms": round(ms, 1), "bytes": len(text.encode("utf-8")), "pages": pages, "ok": r.ok, **({"to": to} if to else {})})
        log[-1]["_text"] = text
        return r.ok, text, r.structured
    return call


# words by which an MCP tells that its reply is not whole; what follows them says about what
MARK = re.compile(r"неполн\w*|не полн\w*|не учтен\w*|могли остаться|не заверш\w+|показан\w* (?:первые|только)[^\n]{0,20}|\"complete\"\s*:\s*false|incomplete|\bpartial|"
                  r"truncated\W{1,6}true|has_?more\W{1,6}true|not all |there may be more|\d+ more [^|\n]{1,40} omitted|skipped_\w+|too_large|\"warnings?\"\s*:\s*\[\s*[{\"]", re.I)


def replies(log):
    """every reply of the answer: head and tail, and each word about its completeness with its surroundings, from the whole text"""
    out = []
    for x in log:
        t = x["_text"]; seen = {}
        for m in MARK.finditer(t):
            seen.setdefault(m.group(0).lower(), re.sub(r"\s+", " ", t[max(0, m.start() - 150):m.end() + 250]))
        out.append({"tool": x["tool"], **({"to": x["to"]} if "to" in x else {}), "text": hp.clip(t), "marks": list(seen.values())[:8]})
    return out[:12]


def ask(c, server, q, variant, ctx):
    log = []; c2 = ctx.get("ext_client"); call = make_call(c, server, log, "main" if c2 else None)
    v = q["vars"]; err = None; ans = None; raw = ""
    if c2:
        ctx = {**ctx, "call_ext": make_call(c2, server, log, "ext")}
    t0 = time.perf_counter()
    try:
        if "run" in variant:
            ans = variant["run"](call, v, ctx)
        else:
            ok, raw, st = call(variant["tool"], variant["args"](v, ctx))
            if not ok:
                err = raw[-600:]
            ans = variant["norm"](raw, st, v, ctx)
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}\n{traceback.format_exc(limit=3)}"[-900:]
    ms = (time.perf_counter() - t0) * 1000
    try:
        s = w.score(q, ans) if err is None or ans is not None else {"verdict": "error"}
    except Exception as exc:
        s = {"verdict": "unscored", "note": f"{type(exc).__name__}: {exc}"}
    if s["verdict"] == "error" and "truth_origin" in q:      # nothing answered: the totals by source are still needed
        s = {**w.score(q, None), **s}
    if not raw and s.get("verdict") != "ok" and log:      # an adapter of several calls: keep its last reply when it failed
        raw = log[-1]["_text"]
    items, origins = w.unwrap(ans)
    a_store = items[:200] if isinstance(items, list) else items
    if items is not ans:
        a_store = {**ans, "items": a_store, "origins": origins[:200] if isinstance(origins, list) else origins}
    return {"tool": variant.get("tool") or "+".join(x["tool"] for x in log), "calls": len(log),
            "ms": round(ms, 1), "call_ms": [x["ms"] for x in log],
            **({"call_to": [x["to"] for x in log]} if c2 else {}), "bytes": sum(x["bytes"] for x in log),
            "answer": a_store, "n_answer": len(items) if isinstance(items, list) else None,
            "canon": None if ans is None else json.dumps(w.canon_for_compare(q, ans), sort_keys=True, ensure_ascii=False, default=repr),
            **s, "error": err, "raw": hp.clip(raw) if raw else None, **({"replies": replies(log)} if ctx.get("keep_replies") else {})}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("server"); ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=2); ap.add_argument("--ops", nargs="*"); ap.add_argument("--ids", nargs="*")
    ap.add_argument("--per-op", type=int); ap.add_argument("--modes", nargs="*", default=["0", "F"])
    ap.add_argument("--questions", required=True); ap.add_argument("--dump")
    ap.add_argument("--version"); ap.add_argument("--config")
    ap.add_argument("--variant", choices=["main", "ext"]); ap.add_argument("--ext")
    ap.add_argument("--replies", action="store_true", help="keep every reply with its marks of completeness, for right answers too")
    ap.add_argument("--url"); ap.add_argument("--project"); ap.add_argument("--ext-project")
    a = ap.parse_args()
    if a.variant and a.dump:
        ap.error("--variant and --dump both choose the workspace")
    if a.variant == "ext" and not a.ext:
        import build_index
        build_index.overlay()
        d = build_index.dump_dir("ext")
        if not d:
            ap.error("--variant ext needs --ext NAME or the line ext in machine.yaml")
        a.ext = build_index.read_extension(d)["name"]
    if (a.server == "edt") != bool(a.url and a.project):
        ap.error("edt, and only edt, takes --url and --project")
    if a.server == "bslan" and not a.dump:
        ap.error("bslan needs --dump DIR")
    if a.server not in ("bslan", "edt") and not a.variant and not (a.version and a.config):
        ap.error("--variant main|ext, or --version and --config")
    if bool(a.ext) != bool(a.ext_project) and a.server == "edt":
        ap.error("edt: --ext and --ext-project go together")
    ad = importlib.import_module(f"adapters_{a.server}").ADAPTERS
    qs, seen, no = [], {}, set()
    for q in json.loads(Path(a.questions).read_text(encoding="utf-8")):
        if (a.ops and q["op"] not in a.ops) or (a.ids and q["id"] not in a.ids):
            continue
        if q["op"] not in ad:
            no.add(q["op"])
            continue
        seen[q["op"]] = seen.get(q["op"], 0) + 1
        if a.per_op and seen[q["op"]] > a.per_op:
            continue
        if q.get("vars", {}).get("part") == "ext" and "origin" not in q["vars"]:   # the extension questions call the source "part"
            q["vars"]["origin"] = "ext"
        qs.append(q)
    print(f"{len(qs)} questions, {len({q['op'] for q in qs})} operations", flush=True)
    if no:
        print("no adapter, not asked: " + ", ".join(sorted(no, key=lambda x: [int(n) for n in x[1:].split(".")])), flush=True)
    rows = []; out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    base = {"server": a.server, **({"ext_name": a.ext} if a.ext else {})}
    if a.server == "edt":
        with HttpClient(a.url) as c:
            c.initialize()
            run_rounds(c, a, ad, qs, {**base, "project": a.project, "ext_project": a.ext_project}, rows, out)
        return
    import ctypes                    # the MCP is our child: its processors are inherited, also for servers without a daemon
    env.set_affinity(ctypes.windll.kernel32.GetCurrentProcessId(), hp.MASK)
    if a.server == "bslan":
        mod = sys.modules["adapters_bslan"]
        ws, command, e = bslan_server(a.dump, a.ext, mod.project_file)
        with StdioClient(command, cwd=str(ws), env=e) as c:
            c.initialize()
            bslan_wait(c, mod.READY, mod.is_ready)
            run_rounds(c, a, ad, qs, {**base, "ws": str(ws)}, rows, out)
        return
    s = stand_server(a)
    if a.dump:
        use_dump(s, a.dump)
    s.load_secrets()
    if a.dump:
        index_once(s, hp.MASK)
    s.start_daemon(hp.MASK); e = s.client_entry()
    try:
        with StdioClient(e["command"], cwd=e["cwd"], env=e["env"]) as c:
            c.initialize()
            for tool, args in ready_calls(a.server, hp.sp.READY.get(a.server), a.ext):
                for _ in range(900):
                    if c.call(tool, args, timeout=300).ok:
                        break
                    time.sleep(1)
            with ext_client(s, a.ext) if a.server == "feenlace" and a.ext else contextlib.nullcontext() as c2:
                run_rounds(c, a, ad, qs, {**base, "ws": str(s.ws), **({"ext_client": c2} if c2 else {})}, rows, out)
    finally:
        s.stop_daemon(); s.stop_spawned()


def ready_calls(server, ready, ext):
    """the calls that must succeed before the first question. unica has an index per source set and a search without scope tells
    about one of them only: with an extension each set is asked, else the first question waits for the other index"""
    if not ready:
        return []
    if server == "unica" and ext:
        return [(ready["tool"], {**ready["args"], "scope": f"{s}:Configuration"}) for s in ("main", ext)]
    return [(ready["tool"], ready["args"])]


def stand_server(a):
    import build_index
    build_index.overlay()
    if not a.variant:
        return env.Server(a.server, a.version, a.config)
    ver, cid = build_index.VER_OF[a.variant][a.server], build_index.CFG[a.variant]
    home = Path(env.machine()["work"]) / "homes" / cid / f"{a.server}-{ver}"      # before env.Server, which copies the whole dump
    if not (home / "index.done").exists():
        raise SystemExit(f"no finished index in {home}: run olymp2/build_index.py --variant {a.variant} first")
    s = env.Server(a.server, ver, cid)
    if a.ext and not (s.ws / build_index.LAYOUT[a.server][1].format(name=a.ext)).is_dir():
        raise SystemExit(f"no extension {a.ext} in {s.ws}")
    return s


def rlm_sessions(c, ws, ext):
    """sessions are opened and closed outside the timing: a user opens one per task, not per question"""
    def start(d):    # 300 s per call: the largest the schema allows; the default of 45 s cuts whole-dump searches
        r = c.call("rlm_start", {"query": "probe", "path": str(d), "domains": [], "execution_timeout_seconds": 300}, timeout=600)
        x = hp.sp._json(r.text)
        x = hp.sp._json(x["result"]) if isinstance(x, dict) and isinstance(x.get("result"), str) else x
        if r.is_error or not isinstance(x, dict) or not x.get("session_id"):
            raise RuntimeError("rlm_start failed: " + r.text[:300])
        return x["session_id"]
    got = {"rlm_session": start(ws)}
    if ext:
        d = Path(ws) / "cfe" / ext
        got["rlm_session_ext"] = start(d)
    return got


def run_rounds(c, a, ad, qs, base, rows, out):
    for rnd in range(1, a.rounds + 1):
        for q in qs:
            for vi, variant in enumerate(ad[q["op"]]):
                if variant["mode"] not in a.modes or variant.get("needs") == "call_ext" and "ext_client" not in base:
                    continue
                ctx = {**base, "keep_replies": a.replies}; sessions = {}
                try:
                    if a.server == "rlm":
                        sessions = rlm_sessions(c, base["ws"], a.ext); ctx.update(sessions)
                    row = ask(c, a.server, q, variant, ctx)
                finally:
                    for sid in sessions.values():
                        c.call("rlm_end", {"session_id": sid}, timeout=60)
                rows.append({"server": a.server, "round": rnd, "id": q["id"], "op": q["op"], "class": q["class"],
                             "mode": variant["mode"], "variant": vi, "vnote": variant.get("note"), **row})
                print(f"r{rnd} {q['op']:6} {q['id']:22} {variant['mode']}/{vi} {row['verdict']:10} "
                      f"{row.get('found')}/{row.get('total')} +{row.get('extra')} {row['ms']:9.1f} ms "
                      f"{str(row.get('error') or row.get('note') or '')[:80]!r}", flush=True)
                out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
