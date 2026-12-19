"""Caller reference for the direct probes: exported methods of common modules with their callers counted from the dump.

negprobe.py and `fullprobe.py freeze` build their near misses from this list (module, method, how many common modules
export a method of that name); the list is computed from the dump alone, with a fixed seed.

    python tools/recount.py <config> [--out <file.json>]    # default: <work>/probe/recount.json from machine.yaml

Picked: methods of modules that are also reached as CommonModule("X"), with 3-40 caller procedures, at least one of
them through a module variable or CommonModule("X"); in the order of a shuffle with the seed, the first --n of them.
"""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import env                             # noqa: E402
from generators import bsl, metadata              # noqa: E402


def reference(root: Path, n: int = 150, seed: int = 7) -> list[dict]:
    factory = bsl.factory_modules(root)
    exported = bsl.exported_methods(root, server_only=False)
    namesakes: dict[str, int] = {}
    for _, m in exported:
        namesakes[m.lower()] = namesakes.get(m.lower(), 0) + 1
    picked = [x for x in exported if x[0].lower() in factory]
    random.Random(seed).shuffle(picked)
    rows = []
    for module, method in picked:
        sites = bsl.callers(root, module, method)
        procs = {(c["file"], c["procedure"]) for c in sites}
        forms = [c["form"] for c in sites]
        if not (3 <= len(procs) <= 40) or not any(f in ("variable", "common-module") for f in forms):
            continue
        rows.append({"module": module, "method": method, "namesakes": namesakes[method.lower()],
                     "truth": sorted(procs), "forms": {f: forms.count(f) for f in sorted(set(forms))}})
        if len(rows) == n:
            break
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--out", help="default: <work>/probe/recount.json")
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    metadata.set_language(env.manifest("configs", a.config).get("language", "ru"))
    rows = reference(Path(env.config_paths(a.config)["xml"]), a.n, a.seed)
    out = Path(a.out) if a.out else Path(env.machine()["work"]) / "probe" / "recount.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} methods -> {out}")


if __name__ == "__main__":
    main()
