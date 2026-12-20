"""Regression probe by classes of reported defects: the same questions to every server, scored against the dump.

The classes come from the defects reported to the projects (and the checks list, docs/MCP-CHECKS.md): object
composition for every kind of object that has attributes and tabular sections; the kind and the name spelled as a
user or an agent types them; a method name in another case. Every question is scored against the reference computed
from the dump, not against the server's own base answer: a server that fails the base spelling fails the variants too.

    python tools/regprobe.py <server> <version> erp-we-2.6.3.45 --out <file.json> [--ask unica+graph] [--mask 3F000]
"""
import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import env, serverprobe as sp          # noqa: E402
from bench.mcp_client import connect             # noqa: E402
from generators import metadata                   # noqa: E402

# kinds whose composition is header attributes plus tabular sections (registers are left out: their dimensions and
# resources are reported under different keys by different servers)
KINDS = ("Catalog", "Document", "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes",
         "ExchangePlan", "BusinessProcess", "Task", "DataProcessor", "Report")
SPELLED = ("Catalog", "Document", "DataProcessor", "ChartOfCharacteristicTypes", "Report")


def cases(root: Path, frozen: list[dict], seed: int) -> list[dict]:
    rnd = random.Random(seed)
    out = []
    picked = {}
    for kind in KINDS:
        names = [n for n in metadata.list_objects(root, kind) if not n.lower().startswith(("delete", "удалить"))
                 and 3 <= len(metadata.composition(root, kind, n)) <= 30]
        picked[kind] = sorted(rnd.sample(names, min(2, len(names))))
        for name in picked[kind]:
            out.append({"class": "members.kind", "kind": "members", "vars": {"kind": kind, "name": name, "name_as": name},
                        "truth": metadata.composition(root, kind, name)})
    for kind in SPELLED:
        for name in picked[kind][:2 if kind in ("Catalog", "Document") else 1]:
            truth = metadata.composition(root, kind, name)
            base = {"kind": kind, "name": name, "name_as": name}
            for cls, v in (("kind-plural", {"kind": metadata.FOLDERS[kind]}), ("kind-lower", {"kind": kind.lower()}),
                           ("kind-russian", {"kind": metadata.RU_SINGULAR[kind]}),
                           ("kind-russian-plural", {"kind": metadata.RU_PLURAL[kind]}),
                           ("name-lower", {"name_as": name.lower()}), ("name-upper", {"name_as": name.upper()})):
                out.append({"class": "members." + cls, "kind": "members", "vars": {**base, **v}, "truth": truth})
    seen = set()
    callers = [q for i in frozen for q in sp.questions(i) if q.kind == "callers"]
    for q in callers:
        m = q.vars["method"]
        if m.lower() in seen or m == m.lower() or len(seen) >= 10:
            continue
        seen.add(m.lower())
        out.append({"class": "callers.name-lower", "kind": "callers", "vars": {**q.vars, "method": m.lower()},
                    "truth": q.truth})
    for q in [q for i in frozen for q in sp.questions(i) if q.kind == "subscriptions"]:
        o = q.vars["object"]
        for cls, v in (("kind-plural", {"skind": "Documents"}), ("kind-russian", {"skind": "Документ"}),
                       ("kind-russian-plural", {"skind": "Документы"}), ("name-lower", {"object": o.lower()})):
            out.append({"class": "subscriptions." + cls, "kind": "subscriptions", "vars": {**q.vars, **v},
                        "truth": q.truth})
    return out


def frozen_dirs(work: Path, names: list[str]) -> list[Path]:
    """The frozen task sets the caller and subscription questions come from: a missing one would drop its classes
    without a word, so it stops the probe."""
    dirs = [work / "frozen" / n for n in names]
    missing = [str(d) for d in dirs if not d.is_dir()]
    if missing:
        raise SystemExit(f"frozen set not found: {', '.join(missing)} (python -m bench freeze, see README)")
    return dirs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("server"); ap.add_argument("version"); ap.add_argument("config")
    ap.add_argument("--mask", default="3F000"); ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--frozen", nargs="+", default=["erp-we-v1", "erp-we-impact-v1", "erp-we-impact-v2"])
    ap.add_argument("--ask", help="adapter set to ask with, e.g. unica+graph (default: the server id)")
    a = ap.parse_args()
    env.set_affinity(os.getpid(), "0x" + a.mask)
    s = env.Server(a.server, a.version, a.config)
    s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
    metadata.set_language(env.manifest("configs", a.config).get("language", "ru"))
    cs = cases(Path(s.xml_src), sp.load_frozen(frozen_dirs(Path(env.machine()["work"]), a.frozen)), a.seed)
    ask_id = a.ask or a.server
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
                q = sp.Question("reg", k["kind"], k["vars"], k["truth"])
                repo = sp.START[a.server](c, s.ws) if a.server in sp.START else "default"
                try:
                    r = sp.ask(c, ask_id, q, repo, available)
                finally:
                    if a.server in sp.START:
                        c.call(sp.END[a.server], {"session_id": repo}, timeout=60)
                verdict = ("no tool" if r.tool is None else "error" if r.error
                           else "full" if r.found == r.total else "partial" if r.found else "empty")
                rows.append({"class": k["class"], "vars": k["vars"], "verdict": verdict, "found": r.found,
                             "total": r.total, "extra": r.extra, "error": (r.error or "")[:200], "reply": r.raw[:300]})
                print(f"{k['class']:32} {json.dumps(k['vars'], ensure_ascii=False)[:80]:80} {verdict:8} "
                      f"{r.found}/{r.total} +{r.extra}", flush=True)
    finally:
        s.stop_daemon()
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    by = {}
    for r in rows:
        by.setdefault(r["class"], []).append(r["verdict"])
    print()
    for cls, v in by.items():
        print(f"{cls:32} full {v.count('full')}/{len(v)}  " + "  ".join(
            f"{x} {v.count(x)}" for x in ("partial", "empty", "error", "no tool") if v.count(x)))


if __name__ == "__main__":
    main()
