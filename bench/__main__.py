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
    sub.add_parser("doctor")
    sub.add_parser("fetch")
    rp = sub.add_parser("report"); rp.add_argument("suite_id")
    a = ap.parse_args()
    if a.cmd == "freeze":
        inst = tasks.freeze(a.config, Path(env.machine()["work"]) / "frozen" / a.name, a.block, a.task)
        print(f"{len(inst)} instances frozen")
    elif a.cmd == "run":
        run.run_suite(Path(a.suite), a.toolset, a.dry_run, a.limit, a.task, a.mask)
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
