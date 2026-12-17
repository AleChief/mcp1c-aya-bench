"""python -m bench <command> ...   (doctor | fetch | freeze | run | report)"""
import argparse
import sys
from pathlib import Path

from . import env, run, tasks


def main() -> None:
    # the log echoes Cyrillic (task names, check reasons); with stdout redirected to a file Windows picks the ANSI code
    # page, and one unencodable line would stop the whole series
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="bench")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze"); f.add_argument("config"); f.add_argument("name"); f.add_argument("--block"); f.add_argument("--task")
    r = sub.add_parser("run"); r.add_argument("suite"); r.add_argument("--toolset"); r.add_argument("--dry-run", action="store_true"); r.add_argument("--limit", type=int); r.add_argument("--task")
    r.add_argument("--mask", help="hex CPU mask for servers instead of affinity.timing (parallel runners)")
    r.add_argument("--interleave", action="store_true",
                   help="start every slot's server at once and alternate the slots session by session")
    sub.add_parser("doctor")
    sub.add_parser("fetch")
    rp = sub.add_parser("report"); rp.add_argument("suite_id")
    cl = sub.add_parser("claims", help="check the places named in agents' answers against the dump")
    cl.add_argument("suites", nargs="+", help="suite files; their results trees are read")
    p = sub.add_parser("probe", help="ask each frozen task's question straight from the server tool, no agent")
    p.add_argument("config"); p.add_argument("server"); p.add_argument("versions", nargs="+")
    p.add_argument("--frozen", nargs="+", required=True, help="frozen set names under <work>/frozen")
    p.add_argument("--name", required=True, help="results go to <results>/probe/<name>/")
    p.add_argument("--mask", help="hex CPU mask for the server (default affinity.timing)")
    p.add_argument("--ask", help="adapter set to ask with, e.g. unica+graph (default: by the version)")
    p.add_argument("--checks", action="store_true",
                   help="also check answer stability: repeat, small limit, a name that does not exist")
    a = ap.parse_args()
    if a.cmd == "claims":
        import json
        from . import claims
        m = env.machine()
        rows = []
        for sp in a.suites:
            suite = env.load_yaml(Path(sp))
            fr = suite["frozen"] if isinstance(suite["frozen"], list) else [suite["frozen"]]
            insts = {i["instance"]: i for n in fr for i in tasks.load_frozen(Path(m["work"]) / "frozen" / n)}
            root = env.config_paths(suite["config"])["xml"]
            res = Path(m.get("results", "results")) / suite["id"]
            part = claims.verify_suite(res, insts, root)
            (res / "claims.json").write_text(json.dumps(part, ensure_ascii=False, indent=1), encoding="utf-8")
            rows += [{**r, "slot": f"{suite['id']}: {r['slot']}"} for r in part]
        print(claims.table(rows))
        return
    if a.cmd == "probe":
        import json
        from . import serverprobe
        m = env.machine()
        insts = serverprobe.load_frozen([Path(m["work"]) / "frozen" / n for n in a.frozen])
        out = Path(m.get("results", "results")) / "probe" / a.name
        out.mkdir(parents=True, exist_ok=True)
        (out / "cost").mkdir(exist_ok=True)
        for v in a.versions:
            cost = {}
            rows = serverprobe.probe(a.server, v, a.config, insts, a.mask or m["affinity"]["timing"],
                                     checks=a.checks, cost=cost, ask_as=a.ask)
            v = f"{v}@{a.ask.split('+')[-1]}" if a.ask else v
            (out / f"{a.server}-{v}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
            (out / "cost" / f"{a.server}-{v}.json").write_text(json.dumps(cost, ensure_ascii=False), encoding="utf-8")
        rows = [r for f in sorted(out.glob("*.json")) for r in json.loads(f.read_text(encoding="utf-8"))]
        costs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted((out / "cost").glob("*.json"))]
        text = "\n\n".join(x for x in (serverprobe.table(rows), serverprobe.stability_table(rows),
                                         serverprobe.cost_table(costs)) if x)
        (out / "table.md").write_text(text + "\n", encoding="utf-8")
        print(text)
        return
    if a.cmd == "freeze":
        inst = tasks.freeze(a.config, Path(env.machine()["work"]) / "frozen" / a.name, a.block, a.task)
        print(f"{len(inst)} instances frozen")
    elif a.cmd == "run":
        run.run_suite(Path(a.suite), a.toolset, a.dry_run, a.limit, a.task, a.mask, a.interleave)
    elif a.cmd == "fetch":
        from . import fetch
        fetch.fetch_all()
    elif a.cmd == "report":
        from . import report
        print(report.report(a.suite_id))
    elif a.cmd == "doctor":
        m = env.machine()
        for k, v in m["configs"].items():
            for kind, p in v.items():
                print(f"{k}.{kind}: {p} {'OK' if Path(p).exists() else 'MISSING'}")
        for tool in ("claude", "git", "robocopy", m.get("rg", "rg")):
            print(f"{tool}: {'OK' if env.which_ok(tool) else 'MISSING'}")
        left = env.leftover_servers()
        print(f"server processes left from earlier runs: {len(left) or 'none'}")
        for line in left:
            print(f"  {line}  (stop it before a series)")


if __name__ == "__main__":
    main()
