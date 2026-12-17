"""Aggregate results/<suite>/<model>/<toolset>/<instance>/run<k>/{score,meta}.json into tables."""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from pathlib import Path

from . import env


def load(suite_id: str) -> list[dict]:
    root = Path(env.machine()["results"]) / suite_id
    rows = []
    for sc in sorted(root.glob("*/*/*/run*/score.json")):
        if any(part.startswith("_") for part in sc.relative_to(root).parts):
            continue  # _superseded/<reason>/...: runs set aside after a stand defect, kept for the record only
        meta_p = sc.with_name("meta.json")
        s = json.loads(sc.read_text(encoding="utf-8"))
        m = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}
        model, toolset = sc.parts[-5], sc.parts[-4]
        rows.append({**s, "model": model, "slot": toolset, "wall_s": m.get("wall_s"), "out_tok": m.get("output_tokens"),
                     "in_tok": (m.get("input_tokens") or 0) + (m.get("cache_read_tokens") or 0) + (m.get("cache_write_tokens") or 0),
                     "calls": m.get("tool_calls"), "tool_errors": m.get("tool_errors"), "timed_out": m.get("timed_out"),
                     "mcp_calls": sum(v for k, v in (m.get("tool_calls_by_name") or {}).items() if k.startswith("mcp__")),
                     "cost_usd": m.get("cost_usd_reported")})
    return rows


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 1) if xs else None


def summary(rows: list[dict], by: tuple[str, ...]) -> list[dict]:
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r.get(k) for k in by)].append(r)
    out = []
    for key, rs in sorted(groups.items(), key=lambda kv: [str(x) for x in kv[0]]):
        n = len(rs)
        out.append({**dict(zip(by, key)), "n": n, "pass": round(sum(1 for r in rs if r.get("passed")) / n, 3),
                    "wall_med": _med(r["wall_s"] for r in rs), "out_tok_med": _med(r["out_tok"] for r in rs),
                    "in_tok_med": _med(r["in_tok"] for r in rs), "calls_med": _med(r["calls"] for r in rs),
                    "mcp_used": round(sum(1 for r in rs if r["mcp_calls"]) / n, 3),
                    "mcp_calls_med": _med(r["mcp_calls"] for r in rs),
                    "tool_err": sum(r.get("tool_errors") or 0 for r in rs),
                    "timeouts": sum(1 for r in rs if r.get("timed_out")),
                    "cost_sum": round(sum(r.get("cost_usd") or 0 for r in rs), 2)})
    return out


def markdown(table: list[dict]) -> str:
    if not table:
        return "(no results)"
    cols = list(table[0])
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    lines += ["| " + " | ".join("" if r[c] is None else str(r[c]) for c in cols) + " |" for r in table]
    return "\n".join(lines)


def report(suite_id: str) -> str:
    rows = load(suite_id)
    parts = [f"# {suite_id}: {len(rows)} sessions", "", "## By toolset", "", markdown(summary(rows, ("model", "slot"))),
             "", "## By toolset and task", "", markdown(summary(rows, ("slot", "task"))),
             "", "## By toolset and hard class", "", markdown(summary(rows, ("slot", "hard_class")))]
    return "\n".join(parts) + "\n"
