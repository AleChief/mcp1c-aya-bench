"""Check finished sessions again against a corrected reference, without running the agent.

A reference that turns out incomplete (a place the task asks for, which the generator did not count) is fixed in the
generator and frozen under a new set name; this script then scores the answers already in the results tree against
that set. Only read tasks with a set check are rescored: their score depends on the answer text alone. The previous
score is kept next to the new one as score-<old set>.json, so both stay visible.

    python tools/rescore.py <results dir of the suite> <frozen set> --was <old set> [--dry-run]
    python tools/rescore.py results/erp-we-links erp-we-links-v2 --was erp-we-links-v1
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import check, env, tasks          # noqa: E402

KEEP = ("passed", "parsed", "recall", "precision", "missing", "extra", "n_truth", "n_got", "reason")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("frozen")
    ap.add_argument("--was", required=True, help="name of the set the sessions were scored against")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    work = Path(env.machine()["work"])
    insts = {i["instance"]: i for i in tasks.load_frozen(work / "frozen" / a.frozen)}
    old = {i["instance"]: i for i in tasks.load_frozen(work / "frozen" / a.was)}
    changed = {k for k, v in insts.items() if k in old and v["truth"] != old[k]["truth"]}
    n = flips = 0
    for sf in sorted(Path(a.results).rglob("score.json")):
        sc = json.loads(sf.read_text(encoding="utf-8"))
        inst = insts.get(sc.get("instance"))
        if inst is None or sc["instance"] not in changed or inst["check"]["type"] != "set":
            continue
        meta = json.loads((sf.parent / "meta.json").read_text(encoding="utf-8"))
        new = check.score(inst, meta.get("answer", ""))
        n += 1
        flips += new["passed"] != sc["passed"]
        print(f"{sf.parent.relative_to(a.results)}: passed {sc['passed']} -> {new['passed']} "
              f"(r {sc.get('recall')} -> {new.get('recall')}, p {sc.get('precision')} -> {new.get('precision')})")
        if not a.dry_run:
            (sf.parent / f"score-{a.was}.json").write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
            sc = {k: v for k, v in sc.items() if k not in KEEP} | new | {"rescored_from": a.was, "frozen": a.frozen}
            sf.write_text(json.dumps(sc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(changed)} instances with a changed reference, {n} sessions rescored, {flips} changed the verdict")


if __name__ == "__main__":
    main()
