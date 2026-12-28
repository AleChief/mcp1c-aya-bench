"""Rows of the runs: reading them, accuracy and time of every way to ask an operation."""
import collections
import json
import statistics
from pathlib import Path

import scoring as w

NAME = {"regsorm": "code-index-mcp", "rlm": "rlm-tools-bsl", "feenlace": "mcp-1c", "unica": "unica", "bslan": "bsl-analyzer", "edt": "EDT-MCP"}
SERVERS = list(NAME)
FAILED = {"error", "unreadable", "unscored"}
OKV = {"ok"}


def op_key(op):
    return [int(x) for x in op[1:].split(".")]


def load(runs, questions):
    """rows of <runs>/<server>.json, scored again against the questions when the stored answer is complete (the runner keeps
    at most 200 items of a list answer; a longer one keeps the verdict of the run)"""
    Q = {q["id"]: q for q in json.loads(Path(questions).read_text(encoding="utf-8"))}
    out = []
    for s in SERVERS:
        p = Path(runs) / f"{s}.json"
        if p.exists():
            out += json.loads(p.read_text(encoding="utf-8"))
    for r in out:
        r["_v"] = r["variant"]
        if r.get("error") and r.get("answer") is None or (r.get("n_answer") or 0) > 200:
            continue
        r.update(w.score(Q[r["id"]], r.get("answer")))
    return out


def stats(rows):
    """{(op, server, mode): {n, ok, verdicts, warm_ms, cold_ms}} counted on round 1 for verdicts, last round for warm"""
    by = collections.defaultdict(list)
    for r in rows:
        # one key per adapter variant. Not the tool string: a many-call variant glues the tools it really called
        # ("unica.view+unica.view"), so the key split one variant into parts and the best part won
        by[(r["op"], r["server"], r["mode"], r["_v"])].append(r)
    full = {}
    for k, rs in by.items():
        last = max(r["round"] for r in rs)
        first = [r for r in rs if r["round"] == 1]
        warm = [r["ms"] for r in rs if r["round"] == last and r["ms"] is not None]
        cold = [r["ms"] for r in first if r["ms"] is not None]
        scored = [r for r in first if r["verdict"] != "n/a"]
        by_id = collections.defaultdict(set)
        for r in rs:
            by_id[r["id"]].add((r["canon"], r["verdict"]))
        unstable = sum(len(x) > 1 for x in by_id.values())
        errors = sum(r["verdict"] in ("error", "unreadable", "unscored") for r in rs)
        full[k] = {"n": len(first), "scored": len(scored), "ok": sum(r["verdict"] in OKV for r in scored),
                  "verdicts": dict(collections.Counter(r["verdict"] for r in first)),
                  "warm_ms": round(statistics.median(warm), 1) if warm else None,
                  "cold_ms": round(statistics.median(cold), 1) if cold else None,
                  "unstable": unstable, "errors": errors,
                  "tool": "+".join(sorted({t for r in first for t in str(r["tool"]).split("+")})), "note": first[0].get("note") if first else None}
    out = {}                     # best variant per (op, server, mode): most correct, then fastest
    for k, v in full.items():
        kk = k[:3]; cur = out.get(kk)
        if cur is None or rank(v) > rank(cur):
            out[kk] = v
    return out


SPEED_STEP_MS = 100   # among the ways of ONE MCP: speed decides only beyond 0.1 s, after correctness and stability


def rank(v):
    # round 1 time: code-index serve answers a repeated identical call from its response cache (0.2-0.5 ms), so the
    # last round measures the cache, not the tool (regsorm: median 2.6 ms in round 2, 14.1 ms in round 1)
    ms = v["cold_ms"] if v["cold_ms"] is not None else (v["warm_ms"] if v["warm_ms"] is not None else 1e12)
    return (v["ok"], -v.get("unstable", 0), -v.get("errors", 0), -int(ms // SPEED_STEP_MS), -ms)
