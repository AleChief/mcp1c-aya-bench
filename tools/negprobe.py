"""Negative probe: ask a server about things that do not exist in the dump and record what it answers.

The cases are near misses generated mechanically from the dump (fixed seed), the same set for every server:
a method asked in a module that lacks it, a truncated or misspelt name, an object of the wrong kind, a near object
name. The correct answer is always "nothing"; any returned item is a false answer. The reply is also checked for a
hint and for the real (existing) name the near miss was made from - a hint may lead the agent to the wrong object.

    python tools/recount.py erp-we-2.6.3.45      # once: the caller reference the near misses are made from
    python tools/negprobe.py rlm 1.53.0 erp-we-2.6.3.45 --mask 3F000 --out <file.json> [--no-daemon]
"""
import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import env, serverprobe as sp          # noqa: E402
from bench.mcp_client import connect             # noqa: E402

DEF_RX = re.compile(r"^\s*(?:procedure|function|процедура|функция)\s+([\w]+)\s*\(", re.I | re.M)
CATEGORIES = ["callers.wrong-module", "callers.truncated", "definition.truncated", "definition.swapped",
              "members.wrong-kind", "members.near-name", "subscriptions.wrong-kind", "subscriptions.near-name",
              "definition.deleted"]
GONE = "ZzqGone"   # suffix the edit gives a procedure name: the asked name no longer exists in the code


def definitions(ws: Path, cache: Path) -> tuple[set, dict, set]:
    """All procedure names of the dump (lower case), per common module the names it defines, and the names
    defined in more than one module of any kind."""
    if cache.exists():
        d = json.loads(cache.read_text(encoding="utf-8"))
        return set(d["all"]), {k: set(v) for k, v in d["cm"].items()}, set(d["many"])
    allnames, cm, many = set(), {}, set()
    for f in ws.rglob("*.bsl"):
        names = {n.lower() for n in DEF_RX.findall(f.read_text(encoding="utf-8-sig", errors="replace"))}
        many |= names & allnames
        allnames |= names
        rel = f.relative_to(ws).parts
        if len(rel) == 4 and rel[0] == "CommonModules" and rel[3] == "Module.bsl":
            cm[rel[1]] = names
    cache.write_text(json.dumps({"all": sorted(allnames), "cm": {k: sorted(v) for k, v in cm.items()},
                                 "many": sorted(many)}), encoding="utf-8")
    return allnames, cm, many


def load_reference(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} not found: build it with python tools/recount.py <config>")
    return json.loads(path.read_text(encoding="utf-8"))


def cases(ws: Path, reference: list[dict], n: int, seed: int, cache: Path, edits: bool = False,
          module=None) -> list[dict]:
    rnd = random.Random(seed)
    allnames, cm, many = definitions(ws, cache)
    objects = {d.name: {p.stem for p in d.glob("*.xml")} for d in ws.iterdir() if d.is_dir()}
    every = {x.lower() for v in objects.values() for x in v}
    pairs = [(r["module"], r["method"]) for r in reference]
    out = []

    def take(cat, pool, make):
        got, pool = [], list(pool)
        rnd.shuffle(pool)
        for x in pool:
            c = make(x)
            if c and c["vars"] not in [g["vars"] for g in got]:
                got.append({"category": cat, **c})
            if len(got) == n:
                break
        out.extend(got)

    modules = sorted(cm)

    def wrong_module(p):
        m, f = p
        for other in rnd.sample(modules, 40):
            if other != m and f.lower() not in cm[other]:
                return {"kind": "callers", "vars": {"module": other, "method": f}, "real": f"{m}.{f}"}

    def truncated_method(p):
        m, f = p
        if len(f) > 6 and f[:-1].lower() not in allnames:
            return {"kind": "callers", "vars": {"module": m, "method": f[:-1]}, "real": f"{m}.{f}"}

    def truncated_def(p):
        f = p[1]
        if len(f) > 6 and f[:-1].lower() not in allnames:
            return {"kind": "definition", "vars": {"name": f[:-1]}, "real": f}

    def swapped_def(p):
        f = p[1]
        i = len(f) // 2
        s = f[:i - 1] + f[i] + f[i - 1] + f[i + 1:]
        if s != f and s.lower() not in allnames:
            return {"kind": "definition", "vars": {"name": s}, "real": f}

    catalogs, documents = sorted(objects.get("Catalogs", ())), sorted(objects.get("Documents", ()))

    def wrong_kind_members(x):
        if x not in objects.get("Documents", ()):
            return {"kind": "members", "vars": {"kind": "Document", "name": x}, "real": f"Catalog.{x}"}

    def near_members(x):
        if x.endswith("s") and x[:-1].lower() not in every:
            return {"kind": "members", "vars": {"kind": "Catalog", "name": x[:-1]}, "real": f"Catalog.{x}"}

    def wrong_kind_subs(x):
        if x not in objects.get("Documents", ()):
            return {"kind": "subscriptions", "vars": {"object": x}, "real": f"Catalog.{x}"}

    def near_subs(x):
        if len(x) > 6 and x[:-1].lower() not in every:
            return {"kind": "subscriptions", "vars": {"object": x[:-1]}, "real": f"Document.{x}"}

    take("callers.wrong-module", pairs, wrong_module)
    take("callers.truncated", pairs, truncated_method)
    take("definition.truncated", pairs, truncated_def)
    take("definition.swapped", pairs, swapped_def)
    take("members.wrong-kind", catalogs, wrong_kind_members)
    take("members.near-name", catalogs, near_members)
    take("subscriptions.wrong-kind", catalogs, wrong_kind_subs)
    take("subscriptions.near-name", documents, near_subs)
    if edits:   # deleted after the server indexed: the definition is renamed in the workspace, then put back
        unique = [(r["module"], r["method"]) for r in reference if r.get("namesakes") == 1]   # one common module

        def deleted(p):
            m, f = p
            path = (module or (lambda r: ws / r))(f"CommonModules/{m}/Ext/Module.bsl")
            rx = rf"(?im)^(\s*(?:procedure|function|процедура|функция)\s+){re.escape(f)}(\s*\()"
            if f.lower() not in many and path.exists() and len(re.findall(rx, path.read_text(encoding="utf-8-sig", errors="replace"))) == 1:
                return {"kind": "definition", "vars": {"name": f}, "real": f"{m}.{f}",
                        "edit": {"path": str(path), "rx": rx}}
        take("definition.deleted", unique, deleted)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("server"); ap.add_argument("version"); ap.add_argument("config")
    ap.add_argument("--mask", default="3F000"); ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=5); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--reference", help="recount of callers (default: <work>/probe/recount.json from machine.yaml)")
    ap.add_argument("--no-daemon", action="store_true", help="use a daemon that is already running; never stop it")
    ap.add_argument("--ask", help="adapter set to ask with, e.g. regsorm+glob (default: by the version)")
    ap.add_argument("--edits", action="store_true", help="add cases that rename a definition in the workspace "
                    "after the server is up (put back right after the question)")
    ap.add_argument("--settle", type=float, default=5.0, help="seconds between the edit and the question")
    a = ap.parse_args()
    env.set_affinity(os.getpid(), "0x" + a.mask)
    s = env.Server(a.server, a.version, a.config)
    s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
    a.reference = a.reference or str(Path(env.machine()["work"]) / "probe" / "recount.json")
    work = Path(a.reference).parent
    cs = cases(s.xml_src, load_reference(Path(a.reference)), a.n, a.seed,
               work / f"negprobe-defs2-{a.config}.json", a.edits, s.ws_module)
    ask_id = a.server + "+target" if "+target" in a.version and (a.server + "+target", "callers") in sp.ASK else a.server
    ask_id = a.ask or ask_id
    if not a.no_daemon:
        s.start_daemon(a.mask)
    e = s.client_entry()
    rows = []
    try:
        with connect(e) as c:
            c.initialize()
            available = {t["name"] for t in c.list_tools()}
            ready = sp.READY.get(a.server)
            if ready:
                for _ in range(600):
                    if c.call(ready["tool"], ready["args"], timeout=300).ok:
                        break
                    time.sleep(1)
            for k in cs:
                q = sp.Question("neg", k["kind"], k["vars"], [])
                ed, src = k.get("edit"), None
                try:   # the rename is put back even when the run is interrupted during the edit or the wait
                    if ed:
                        path = Path(ed["path"]); src = path.read_bytes()
                        text = src.decode("utf-8-sig")
                        new = re.sub(ed["rx"], lambda m: m.group(1) + k["vars"]["name"] + GONE + m.group(2), text, count=1)
                        path.write_bytes((b"\xef\xbb\xbf" if src.startswith(b"\xef\xbb\xbf") else b"") + new.encode("utf-8"))
                        time.sleep(a.settle)
                    repo = sp.START[a.server](c, s.ws) if a.server in sp.START else "default"
                    ans = sp.ask(c, ask_id, q, repo, available)
                finally:
                    if src is not None:
                        path.write_bytes(src)
                if a.server in sp.START:
                    c.call(sp.END[a.server], {"session_id": repo}, timeout=60)
                real_name = k["real"].split(".")[-1]
                asked = json.dumps(k["vars"], ensure_ascii=False).lower()
                low = (ans.raw or "").lower()
                # does the reply point at the existing object the near miss was made from
                points_real = (("catalog" in low) if k["category"].endswith("wrong-kind")
                               else (k["real"].split(".")[0].lower() in low) if k["category"] == "callers.wrong-module"
                               else real_name.lower() in low and real_name.lower() not in asked)
                verdict = ("no tool" if ans.tool is None else "error" if ans.error and not ans.raw
                           else "warned" if ans.items and ans.warned
                           else "FALSE" if ans.items else "hint" if (ans.error or sp._has_hint(ans.raw)) else "bare")
                rows.append({**k, "server": a.server, "version": a.version, "tool": ans.tool, "verdict": verdict,
                             "items": len(ans.items), "sample": [list(x) if isinstance(x, tuple) else x
                                                                 for x in ans.items[:3]],
                             "names_real": bool(points_real),
                             "error": ans.error[:200], "reply": ans.raw[:400]})
                print(f"{k['category']:26} {json.dumps(k['vars'], ensure_ascii=False):60} {verdict:7} "
                      f"items={len(ans.items)} real={'y' if rows[-1]['names_real'] else '-'}", flush=True)
    finally:
        if not a.no_daemon:
            s.stop_daemon()
    if a.edits:
        import subprocess
        st = subprocess.run(["git", "-C", str(s.ws), "status", "--porcelain"], capture_output=True, text=True).stdout
        print("workspace after edits:", st.strip() or "clean")
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    by = {}
    for r in rows:
        by.setdefault(r["category"], []).append(r["verdict"])
    for cat in CATEGORIES:
        v = by.get(cat, [])
        print(f"{cat:26} FALSE {v.count('FALSE')}/{len(v)}  warned {v.count('warned')}  hint {v.count('hint')}  bare {v.count('bare')}  "
              f"error {v.count('error')}  no tool {v.count('no tool')}")


if __name__ == "__main__":
    main()
