"""Variant probe: ask a server the same question spelled differently and compare with its own base answer.

Names of 1C metadata and BSL identifiers are case-insensitive, and a kind has several spellings a user or an agent
may type (Catalog, Catalogs, catalog, the Russian word). The base form is the one the reference probe uses; every
variant must return the same items. A variant that returns fewer items, nothing, or an error is a search defect the
agent meets as "not found".

    python tools/varprobe.py regsorm 1.20.0 erp-we-2.6.3.45 --out <file.json> [--n 10] [--ask regsorm+glob]
"""
import argparse
import json
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import env, serverprobe as sp          # noqa: E402
from bench.mcp_client import StdioClient          # noqa: E402

RU = {"Catalog": ("Справочник", "Справочники"), "Document": ("Документ", "Документы")}


def cases(ws: Path, frozen: list[dict], n: int, seed: int) -> list[dict]:
    rnd = random.Random(seed)
    out = []
    callers = [q for i in frozen for q in sp.questions(i) if q.kind == "callers"]
    seen = set()
    for q in callers:
        m = q.vars["method"]
        if m.lower() in seen or m in (m.lower(), m.upper()):
            continue
        seen.add(m.lower())
        for kind in ("callers", "definition"):
            base = dict(q.vars) if kind == "callers" else {"name": m}
            key = "method" if kind == "callers" else "name"
            out.append({"kind": kind, "base": base, "variants": {"name-lower": {**base, key: m.lower()},
                                                                  "name-upper": {**base, key: m.upper()}}})
    for folder, kind in (("Catalogs", "Catalog"), ("Documents", "Document")):
        names = sorted(f.stem for f in (ws / folder).glob("*.xml"))
        for name in rnd.sample(names, min(n, len(names))):
            base = {"kind": kind, "name": name, "name_as": name}
            ru, rus = RU[kind]
            out.append({"kind": "members", "base": base, "variants": {
                "name-lower": {**base, "name_as": name.lower()}, "name-upper": {**base, "name_as": name.upper()},
                "kind-plural": {**base, "kind": kind + "s"}, "kind-lower": {**base, "kind": kind.lower()},
                "kind-russian": {**base, "kind": ru}, "kind-russian-plural": {**base, "kind": rus}}})
            if kind == "Document":
                b = {"object": name}
                out.append({"kind": "subscriptions", "base": b, "variants": {
                    "name-lower": {"object": name.lower()}, "name-upper": {"object": name.upper()},
                    "kind-plural": {**b, "skind": "Documents"}, "kind-lower": {**b, "skind": "document"},
                    "kind-russian": {**b, "skind": "Документ"}, "kind-object": {**b, "skind": "DocumentObject"}}})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("server"); ap.add_argument("version"); ap.add_argument("config")
    ap.add_argument("--mask", default="3F000"); ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=10); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--frozen", nargs="+", default=["erp-we-v1", "erp-we-impact-v1", "erp-we-impact-v2"])
    ap.add_argument("--ask", help="adapter set to ask with, e.g. regsorm+glob (default: the server id)")
    a = ap.parse_args()
    env.set_affinity(os.getpid(), "0x" + a.mask)
    s = env.Server(a.server, a.version, a.config)
    s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
    work = Path(env.machine()["work"]) if hasattr(env, "machine") else Path(a.out).resolve().parents[1]
    cs = cases(s.src, sp.load_frozen([work / "frozen" / f for f in a.frozen]), a.n, a.seed)
    ask_id = a.ask or a.server
    s.start_daemon(a.mask)
    e = s.client_entry()
    rows = []

    def ask(c, available, kind, v):
        repo = sp.START[a.server](c, s.ws) if a.server in sp.START else "default"
        try:
            return sp.ask(c, ask_id, sp.Question("var", kind, v, []), repo, available)
        finally:
            if a.server in sp.START:
                c.call(sp.END[a.server], {"session_id": repo}, timeout=60)

    try:
        with StdioClient(e["command"], cwd=e["cwd"], env=e["env"]) as c:
            c.initialize()
            available = {t["name"] for t in c.list_tools()}
            ready = sp.READY.get(a.server)
            if ready:
                import time
                for _ in range(600):
                    if c.call(ready["tool"], ready["args"], timeout=300).ok:
                        break
                    time.sleep(1)
            for k in cs:
                b = ask(c, available, k["kind"], k["base"])
                base = set(map(str, b.items))
                if b.tool is None or b.error or not base:
                    rows.append({"category": k["kind"] + ".base", "vars": k["base"], "verdict":
                                 "no tool" if b.tool is None else "error" if b.error else "empty", "base": len(base),
                                 "error": b.error[:200], "reply": b.raw[:300]})
                    print(f"{k['kind'] + '.base':30} {json.dumps(k['base'], ensure_ascii=False)[:70]:70} "
                          f"{rows[-1]['verdict']}", flush=True)
                    continue
                for name, v in k["variants"].items():
                    r = ask(c, available, k["kind"], v)
                    got = set(map(str, r.items))
                    verdict = ("same" if got == base and not r.error else "error" if r.error and not got
                               else "empty-hint" if not got and sp._has_hint(r.raw) else "empty" if not got
                               else "fewer" if got < base else "differs")
                    rows.append({"category": f"{k['kind']}.{name}", "vars": v, "verdict": verdict, "base": len(base),
                                 "got": len(got), "lost": len(base - got), "extra": len(got - base),
                                 "error": r.error[:200], "reply": r.raw[:300]})
                    print(f"{k['kind'] + '.' + name:30} {json.dumps(v, ensure_ascii=False)[:70]:70} {verdict:10} "
                          f"base={len(base)} got={len(got)}", flush=True)
    finally:
        s.stop_daemon()
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    by = {}
    for r in rows:
        by.setdefault(r["category"], []).append(r["verdict"])
    print()
    for cat, v in by.items():
        print(f"{cat:30} same {v.count('same')}/{len(v)}  " + "  ".join(
            f"{x} {v.count(x)}" for x in ("fewer", "differs", "empty-hint", "empty", "error", "no tool") if v.count(x)))


if __name__ == "__main__":
    main()
