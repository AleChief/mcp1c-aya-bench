"""Probe of classes not covered by the frozen sets, asked to rlm-tools-bsl first (other servers can follow).

Classes, each with a reference computed from the dump:
- comment:   a method whose call also stands in a commented-out line of another procedure; that procedure is not a caller;
- manager:   an export method of a document or catalog manager module, called as Documents.X.Method(...) elsewhere;
- metadata:  a common-module method with no call in code, named only in an event subscription or a scheduled job;
- limit:     the callers question with limit=3 for a method that has 8 or more callers: is the cut reported, the total right.

    python tools/rlmprobe.py erp-we-2.6.3.45 --out <file.json> [--n 10]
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
from bench.mcp_client import StdioClient          # noqa: E402
from generators import bsl                        # noqa: E402

ID = r"[A-Za-zА-Яа-яЁё_][\wА-Яа-яЁё]*"
MANAGER_KINDS = {"Documents": ("Documents", "Документы"), "Catalogs": ("Catalogs", "Справочники")}


def _callers_set(root, module, method):
    return {(c["file"], c["procedure"]) for c in bsl.callers(root, module, method)}


def comment_cases(root: Path, n: int, rnd: random.Random) -> list[dict]:
    rx = re.compile(rf"//.*?\b({ID})\s*\.\s*({ID})\s*\(")
    cms = bsl.common_modules(root)
    seen, out = set(), []
    files = sorted(bsl.all_modules(root))
    rnd.shuffle(files)
    for f in files:
        raw, masked = bsl.read_module(str(f))
        procs = bsl.procedures(str(f))
        for i, line in enumerate(raw, 1):
            m = rx.search(line)
            if not m or m.group(1) not in cms or (m.group(1), m.group(2)) in seen:
                continue
            mod, met = m.group(1), m.group(2)
            if met.lower() not in {p.name.lower() for p in bsl.procedures(cms[mod])}:
                continue
            truth = _callers_set(root, mod, met)
            proc = bsl.enclosing(procs, i)
            key = (f.relative_to(root).as_posix(), proc)
            if key in truth or not proc:
                continue
            seen.add((mod, met))
            out.append({"class": "comment", "module": mod, "method": met, "truth": sorted(truth), "bait": list(key)})
            break
        if len(out) >= n:
            break
    return out


def manager_cases(root: Path, n: int, rnd: random.Random) -> list[dict]:
    out = []
    for folder, words in MANAGER_KINDS.items():
        mods = sorted(root.glob(f"{folder}/*/Ext/ManagerModule.bsl"))
        rnd.shuffle(mods)
        for mm in mods:
            obj = mm.parts[-3]
            exports = [p.name for p in bsl.procedures(str(mm)) if p.export]
            idx = bsl.ident_index(str(root))
            for met in [x for x in exports if len(idx.get(x.lower(), ())) in range(2, 20)][:6]:
                files = set(idx.get(obj.lower(), [])) & set(idx.get(met.lower(), []))
                qrx = re.compile(rf"(?<![\wА-Яа-яЁё.])(?:{'|'.join(words)})\s*\.\s*{re.escape(obj)}\s*\.\s*{re.escape(met)}\s*\(", re.I)
                own = re.compile(rf"(?<![\wА-Яа-яЁё.]){re.escape(met)}\s*\(", re.I)
                truth = set()
                for fs in files | {str(mm)}:
                    raw, masked = bsl.read_module(fs)
                    procs = bsl.procedures(fs)
                    for i, line in enumerate(masked, 1):
                        hit = qrx.search(line) or (fs == str(mm) and own.search(line) and not bsl.HEADER.match(line))
                        if hit:
                            truth.add((Path(fs).relative_to(root).as_posix(), bsl.enclosing(procs, i)))
                ext = [t for t in truth if not t[0].startswith(f"{folder}/{obj}/")]
                if 3 <= len(truth) <= 15 and ext:
                    out.append({"class": "manager", "module": f"{folder}.{obj}", "method": met, "truth": sorted(truth)})
                    break
            if sum(1 for o in out if o["module"].startswith(folder)) >= n // 2:
                break
    return out


def metadata_cases(root: Path, n: int, rnd: random.Random) -> list[dict]:
    refs = sorted(bsl._xml_handlers(str(root)))
    rnd.shuffle(refs)
    cms = {k.lower(): (k, v) for k, v in bsl.common_modules(root).items()}
    out = []
    for lmod, lmet in refs:
        if lmod not in cms:
            continue
        mod, path = cms[lmod]
        met = next((p.name for p in bsl.procedures(path) if p.name.lower() == lmet), None)
        if met is None or bsl.callers(root, mod, met):
            continue
        out.append({"class": "metadata", "module": mod, "method": met, "truth": []})
        if len(out) >= n:
            break
    return out


def limit_cases(root: Path, n: int, seed: int) -> list[dict]:
    out = []
    for m in bsl.pick_methods(root, n, seed, min_callers=8, max_callers=40):
        mod, met = (m["module"], m["method"]) if isinstance(m, dict) else m
        out.append({"class": "limit", "module": mod, "method": met, "truth": sorted(_callers_set(root, mod, met))})
    return out


def rlm_call(c, sid, expr: str) -> dict:
    r = c.call("rlm_execute", {"session_id": sid, "code": sp._rlm_code(expr)}, timeout=600)
    return sp._rlm_result(r.text)


def ask(c, sid, k: dict) -> dict:
    lim = 3 if k["class"] == "limit" else 2000
    hint = k["module"]
    expr = (f"(lambda v: {{'callers': [[c['file'], c['caller_name']] for c in v.get('callers') or []], "
            f"'_meta': v.get('_meta'), 'hint': v.get('hint')}})"
            f"(find_callers_context({k['method']!r}, module_hint={hint!r}, limit={lim}))")
    try:
        r = rlm_call(c, sid, expr)
    except ValueError as e:
        return {"error": str(e)[:300]}
    got = {tuple(x) for x in r["callers"]}
    truth = {tuple(x) for x in k["truth"]}
    meta = r.get("_meta") or {}
    res = {"got": len(got), "found": len(got & truth), "total": len(truth), "extra": sorted(got - truth)[:5],
           "n_extra": len(got - truth), "meta": meta, "hint": r.get("hint")}
    if k["class"] == "comment":
        res["bait_returned"] = tuple(k["bait"]) in got
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("config"); ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=10); ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--version", default="1.53.0"); ap.add_argument("--mask", default="3F000")
    a = ap.parse_args()
    env.set_affinity(os.getpid(), "0x" + a.mask)
    s = env.Server("rlm", a.version, a.config)
    s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
    root = Path(s.src)
    rnd = random.Random(a.seed)
    cache = Path(a.out).with_suffix(".cases.json")
    if cache.exists():
        cases = json.loads(cache.read_text(encoding="utf-8"))
    else:
        cases = []
        for name, make in (("metadata", lambda: metadata_cases(root, a.n, rnd)), ("limit", lambda: limit_cases(root, a.n, a.seed)),
                           ("comment", lambda: comment_cases(root, a.n, rnd)), ("manager", lambda: manager_cases(root, a.n, rnd))):
            t = time.time()
            got = make()
            cases += got
            print(f"{name}: {len(got)} cases, {time.time() - t:.0f} s", flush=True)
        cache.write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"cases: {len(cases)}", flush=True)
    e = s.client_entry()
    rows = []
    with StdioClient(e["command"], cwd=e["cwd"], env=e["env"]) as c:
        c.initialize()
        sid = sp._rlm_start(c, s.ws)
        try:
            for k in cases:
                r = ask(c, sid, k)
                rows.append({**k, **r})
                print(f"{k['class']:9} {k['module'] + '.' + k['method']:70.70} "
                      + json.dumps({x: r.get(x) for x in ('found', 'total', 'n_extra', 'bait_returned', 'error')
                                    if x in r}, ensure_ascii=False)
                      + " meta=" + json.dumps({x: (r.get('meta') or {}).get(x) for x in
                                               ('total_callers', 'returned', 'has_more', 'target_exact')}), flush=True)
        finally:
            c.call("rlm_end", {"session_id": sid}, timeout=60)
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
