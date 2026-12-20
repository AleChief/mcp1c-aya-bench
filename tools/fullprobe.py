"""One frozen question set for every server, without an agent, and one verdict rule for all of them.

    python tools/fullprobe.py freeze  <config> --set <cases.json>
    python tools/fullprobe.py run     <server> <version> <config> --set <cases.json> --out <rows.json> [--ask id] [--only "class|class"]
    python tools/fullprobe.py table   <rows.json> ...

Verdicts: ok - every reference item is in the answer (for a question about a missing thing: nothing is returned);
warned - incomplete or false, and the reply itself says so; WRONG - incomplete or false without a word about it;
refused - the tool answered with an error; no tool - the server has no tool for the question.
Extra rows do not change the verdict, they are counted next to it.
"""
import argparse
import json
import os
import random
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench import env, serverprobe as sp          # noqa: E402
from bench.mcp_client import HttpClient, StdioClient  # noqa: E402
from generators import bsl, metadata              # noqa: E402
import negprobe                                   # noqa: E402
import regprobe                                   # noqa: E402

CHAIN = re.compile(rf"{bsl.FACTORY}\s*\(\s*\"(\w+)\"\s*\)\s*\.\s*(\w+)\s*\(", re.I)
SPLIT = re.compile(r"(?<![\w.])(\w+)[ \t]*(?:\n\s*\.|\.[ \t]*\n)\s*(\w+)\s*\(")


# a literal "Module.Method" that makes the platform or a library run the method; the same text also stands in error
# messages, measurement keys and comparisons, and those places call nothing
LAUNCH = re.compile(r"\.\s*(?:Procedure|Handler|OnCancelThread)\s*=|\"MethodName\"|Execute(?:InBackground|Function|Procedure)|"
                    r"Handlers\.Add|ActionDescription_Server|StartTimeConsuming|CallServerProcedure", re.I)


def launches(root: Path, module: str, method: str) -> list[dict]:
    out = []
    for c in bsl.string_refs(root, module, method, bare=False):   # the frozen probe set (cases-v4) was built so
        lines = bsl.read_module(str(root / c["file"]))[0]
        if c["procedure"] and c["procedure"].lower() != method.lower() and LAUNCH.search("\n".join(lines[max(0, c["line"] - 3):c["line"]])):
            out.append(c)
    return out


def by_string(root: Path, seed: int, count: int) -> list[tuple]:
    """Half of the methods also have ordinary calls (a graph answers with rows), half have none (it answers empty)."""
    picked = {True: [], False: []}
    exported = {(m.lower(), p.lower()): (m, p) for m, p in bsl.exported_methods(root, server_only=False)}
    found = set()
    for f in bsl.all_modules(root):
        lines = bsl.read_module(str(f))[0]
        for i, line in enumerate(lines):
            for m in bsl.STRING_NAME.finditer(line):
                key = exported.get((m[1].lower(), m[2].lower()))
                if key and LAUNCH.search("\n".join(lines[max(0, i - 2):i + 1])):
                    found.add(key)
    found = sorted(found)
    random.Random(seed).shuffle(found)
    for module, method in found:
        if all(len(v) >= count // 2 for v in picked.values()):
            break
        called = {(c["file"], c["procedure"]) for c in bsl.callers(root, module, method)}
        if len(called) > 40 or len(picked[bool(called)]) >= count // 2:
            continue
        sites = [c for c in launches(root, module, method) if (c["file"], c["procedure"]) not in called]
        place = (sites[0]["file"], sites[0]["procedure"]) if sites else None
        if sites and [(x[0]["file"], x[0]["procedure"]) for v in picked.values() for _, x in v].count(place) < 2:
            picked[bool(called)].append(({"module": module, "method": method}, sites))   # two per place: variety
    return [("callers.by-string, also called", *x) for x in picked[True]] + [("callers.by-string, only", *x) for x in picked[False]]


def direct_calls(root: Path, seed: int, count: int) -> list[tuple]:
    """Methods called only as Module.Method() or inside their own module: the plain case. The frozen agent tasks, taken
    for the class "callers", were picked for a call through a variable in all but one of them."""
    out = []
    for it in bsl.iter_methods(root, seed):
        sites = bsl.callers(root, it["module"], it["method"])
        if {c["form"] for c in sites} <= {"qualified", "own-module"} and any(c["form"] == "qualified" for c in sites) \
                and not any(c.get("split") for c in sites) and all(c["procedure"] for c in sites):
            out.append(({"module": it["module"], "method": it["method"]}, sites))
            if len(out) == count:
                break
    return out


def freeze(root: Path, work: Path, config: str, seed: int = 23) -> list[dict]:
    rnd, out = random.Random(seed), []

    def add(cls, kind, vars_, truth, subset=False):
        out.append({"class": cls, "kind": kind, "vars": vars_, "truth": truth, "subset": subset})

    frozen = sp.load_frozen([work / "frozen" / f for f in ("erp-we-v1", "erp-we-impact-v1", "erp-we-impact-v2")])
    for q in (q for i in frozen for q in sp.questions(i) if q.kind == "callers"):
        add("callers", "callers", q.vars, q.truth)
    exported = {(m.lower(), p.lower()): (m, p) for m, p in bsl.exported_methods(root, server_only=False)}
    chain, split = set(), set()
    for f in bsl.all_modules(root):
        raw, masked = bsl.read_module(str(f))
        for line in raw:
            for m in CHAIN.finditer(line.split("//")[0]):
                chain.add(exported.get((m[1].lower(), m[2].lower())))
        for m in SPLIT.finditer("\n".join(masked)):
            split.add(exported.get((m[1].lower(), m[2].lower())))
    for mod, met in sorted(x for x in chain if x):
        add("callers.chain", "callers", {"module": mod, "method": met},
            [c for c in bsl.callers(root, mod, met) if c["form"] == "common-module"], True)
    found = []
    for mod, met in sorted(x for x in split if x):
        sites = [c for c in bsl.callers(root, mod, met) if c.get("split") and c["procedure"]]
        if sites:
            found.append((mod, met, sites))
    for mod, met, sites in sorted(rnd.sample(found, min(15, len(found))), key=lambda x: x[:2]):
        add("callers.two-lines", "callers", {"module": mod, "method": met}, sites, True)
    for cls, it, sites in by_string(root, seed, 20):
        add(cls, "callers", {"module": it["module"], "method": it["method"]}, sites, True)
    for i, d in enumerate(bsl.pick_definitions(root, 20, seed)):
        add("definition" if i % 2 else "definition.name-lower", "definition",
            {"name": d["procedure"] if i % 2 else d["name"]}, bsl.definition_truth(root, d["file"], d["procedure"]))
    for kind in ("Document", "Catalog"):
        got = []
        for n in rnd.sample(metadata.list_objects(root, kind), 60):
            t = sorted({x["subscription"] for x in metadata.subscriptions_for(root, kind, n)})
            if t and len(got) < 6 and tuple(t) not in {tuple(g[1]) for g in got}:
                got.append((n, t))
        for n, t in got:
            add("subscriptions", "subscriptions", {"object": n, "skind": kind}, t)
    for c in regprobe.cases(root, frozen, 11):
        add({"members.kind": "members", "callers.name-lower": "callers.name-lower"}.get(
            c["class"], c["class"].split(".")[0] + (".kind-spelling" if ".kind-" in c["class"] else ".name-case")),
            c["kind"], c["vars"], c["truth"])
    for vars_, sites in direct_calls(root, seed, 20):
        add("callers.direct", "callers", vars_, sites)
    ref = negprobe.load_reference(work / "probe" / "recount.json")
    for c in negprobe.cases(root, ref, 10, 7, work / "probe" / f"negprobe-defs2-{config}.json"):
        add("missing." + c["category"], c["kind"], c["vars"], [])
    return out


def strict_flags(raw: str) -> list[str]:
    """Machine marks of doubt anywhere in the reply, outside the rows themselves."""
    return sorted(set(re.findall(r'\\?"(?:complete\\?": ?false|partial\\?": ?true|truncated\\?": ?true|has_more\\?": ?true|'
                                 r'target_exact\\?": ?false|catalog_complete\\?": ?false)', raw)))


NOT_FOUND = re.compile(r"не найден|нет\s+[\u2014-]+\s+ни в|not found|no such|не существует|is not registered|missing or ambiguous|не объявлен", re.I)


def verdict(r: dict) -> str:
    """Judged from the stored row alone: a changed rule needs no new run."""
    missing = r["class"].startswith("missing.")
    if not r.get("tool"):
        return "no tool"
    # a tool that takes no module cannot be blamed for not checking it
    if r["class"] == "missing.callers.wrong-module" and r["vars"]["module"].lower() not in json.dumps(r["args"], ensure_ascii=False).lower():
        return "no tool"
    # the server asked to repeat the call: no answer was given, so it is neither a miss nor a right "nothing found"
    if "task_transport_failed" in r["raw"]:
        return "refused"
    if r["error"]:
        return "ok" if missing and NOT_FOUND.search(r["error"] + r["raw"]) else "refused"
    doubt = r["truncated"] or r["warned"] or bool(r["flags"]) or (not r["items"] and r["hint"])
    good = not r["items"] if missing else r["found"] == r["total"]
    return "ok" if good else "warned" if doubt else "WRONG"


# the tool that answers "who calls" in feenlace is a text search: a name inside a string has no call bracket after it
# questions of a frozen set found wrong afterwards: kept in the raw rows, left out of the table, with the reason
EXCLUDED = {("callers.by-string, also called", "WhenDefiningRelatedObjects"): "the literal is a name for an error text"}
ASK_FOR_CLASS = {("feenlace+word", c): "feenlace" for c in ("callers.by-string, also called", "callers.by-string, only")}


def run(a) -> None:
    env.set_affinity(os.getpid(), "0x" + a.mask)
    cases = json.loads(Path(a.set).read_text(encoding="utf-8"))
    if a.only:
        cases = [c for c in cases if any(c["class"].startswith(x) for x in a.only.split("|"))]
    # the first questions of every class go first: a broken check shows itself in minutes, not after the whole run
    seen, rank = {}, []
    for c in cases:
        seen[c["class"]] = seen.get(c["class"], 0) + 1
        rank.append(seen[c["class"]])
    cases = [c for n, c in sorted(zip(rank, cases), key=lambda x: (x[0] > a.pilot, 0)) if not a.pilot_only or n <= a.pilot]
    ask_id, rows = a.ask or a.server, []
    if a.server == "edt-mcp":      # runs inside the bench EDT (port 8790), started by hand with the project imported
        s = None
        client = HttpClient(env.manifest("servers", "edt-mcp")["mcp"]["url"])
    else:
        s = env.Server(a.server, a.version, a.config)
        s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
        s.start_daemon(a.mask)
        e = s.client_entry()
        client = StdioClient(e["command"], cwd=e["cwd"], env=e["env"])
    try:
        with client as c:
            c.initialize()
            available = {t["name"] for t in c.list_tools()}
            ready = sp.READY.get(a.server)
            for _ in range(600 if ready else 0):
                if c.call(ready["tool"], ready["args"], timeout=300).ok:
                    break
                time.sleep(1)
            for k in cases:
                q = sp.Question("full", k["kind"], k["vars"], k["truth"])
                repo = sp.START[a.server](c, s.ws) if s and a.server in sp.START else "default"
                r = sp.ask(c, ASK_FOR_CLASS.get((ask_id, k["class"]), ask_id), q, repo, available)
                if a.server in sp.END:
                    c.call(sp.END[a.server], {"session_id": repo}, timeout=60)
                rows.append({"class": k["class"], "vars": k["vars"], "subset": k["subset"], "tool": r.tool, "found": r.found,
                             "total": r.total, "extra": r.extra, "items": len(r.items), "flags": strict_flags(r.raw),
                             "hint": sp._has_hint(r.raw), "truncated": r.truncated, "warned": r.warned, "error": r.error,
                             "missed": r.missed[:10], "args": r.args,
                             "extra_items": [list(i) if isinstance(i, tuple) else i for i in r.items
                                             if (tuple(i) if isinstance(i, (list, tuple)) else i) not in
                                             {(t["file"], t["procedure"]) if isinstance(t, dict) else t for t in k["truth"]}][:40],
                             "raw": r.raw if len(r.raw) < 6000 else r.raw[:4500] + "\n...\n" + r.raw[-1500:]})
                v = rows[-1]["verdict"] = verdict(rows[-1])
                print(f"{k['class']:30} {json.dumps(k['vars'], ensure_ascii=False)[:86]:86} {v:8} {r.found}/{r.total} "
                      f"+{r.extra} {(r.error or '')[:60]!r}", flush=True)
                Path(a.out).write_text(json.dumps({"server": a.server, "version": a.version, "ask": ask_id, "rows": rows},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        if s:
            s.stop_daemon()


def table(files: list[str]) -> None:
    data = [json.loads(Path(f).read_text(encoding="utf-8")) for f in files]
    merged = {}                 # a later file replaces the classes it holds: only a bad class is asked again
    for d in data:
        m = merged.setdefault((d["server"], d["version"]), {**d, "rows": []})
        new = {r["class"] for r in d["rows"]} | ({"callers.by-string"} if any("by-string," in r["class"] for r in d["rows"]) else set())
        m["rows"] = [r for r in m["rows"] if r["class"] not in new] + d["rows"]
    data = list(merged.values())
    for d in data:
        d["rows"] = [r for r in d["rows"] if (r["class"], r["vars"].get("method")) not in EXCLUDED]
    for d in data:
        for r in d["rows"]:
            r.setdefault("tool", "x" if r["args"] else None)
            r["verdict"] = verdict(r)
    classes = list(dict.fromkeys(("missing" if r["class"].startswith("missing") else r["class"]) for d in data for r in d["rows"]))
    print("| class | " + " | ".join(f"{d['server']} {d['version']}" for d in data) + " |")
    print("|---" * (len(data) + 1) + "|")
    for cls in classes + ["TOTAL"]:
        cells = []
        for d in data:
            v = [r["verdict"] for r in d["rows"] if cls == "TOTAL" or r["class"] == cls or (cls == "missing" and r["class"].startswith("missing"))]
            cells.append(f"{v.count('ok')}/{len(v)}" + "".join(f" {n[0] if n != 'WRONG' else 'W'}{v.count(n)}" for n in
                                                             ("WRONG", "warned", "refused", "no tool") if v.count(n)))
        print(f"| {cls} | " + " | ".join(cells) + " |")
    print("\nextra rows on complete caller answers, median:",
          {f"{d['server']} {d['version']}": statistics.median([r["extra"] for r in d["rows"] if r["class"] == "callers" and r["verdict"] == "ok"] or [0]) for d in data})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze"); f.add_argument("config"); f.add_argument("--set", required=True)
    r = sub.add_parser("run")
    for x in ("server", "version", "config"):
        r.add_argument(x)
    r.add_argument("--set", required=True); r.add_argument("--out", required=True); r.add_argument("--ask"); r.add_argument("--only")
    r.add_argument("--mask", default="3F000"); r.add_argument("--pilot", type=int, default=2)
    r.add_argument("--pilot-only", action="store_true", help="ask only the first --pilot questions of every class")
    t = sub.add_parser("table"); t.add_argument("files", nargs="+")
    a = ap.parse_args()
    if a.cmd == "freeze":
        metadata.set_language(env.manifest("configs", a.config).get("language", "ru"))
        cs = freeze(Path(env.config_paths(a.config)["xml"]), Path(env.machine()["work"]), a.config)
        Path(a.set).write_text(json.dumps(cs, ensure_ascii=False, indent=1), encoding="utf-8")
        n = {}
        for c in cs:
            n[c["class"]] = n.get(c["class"], 0) + 1
        print(len(cs), n)
    elif a.cmd == "run":
        run(a)
    else:
        table(a.files)


if __name__ == "__main__":
    main()
