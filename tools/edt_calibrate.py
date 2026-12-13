"""Time correction for EDT-MCP sessions that ran with EDT pinned to one class of cores.

The bench EDT ran on the E-cores while the other servers ran unpinned, so EDT-MCP session times are not comparable as
they are. This script measures the ratio k = time(all cores) / time(E-cores) by replaying the read-only EDT-MCP calls
recorded in the transcripts against the same EDT, switching its affinity between rounds (interleaved, so drift in the
machine load hits both sides alike), and then rescales the EDT share of every session:

    corrected = wall - edt_time + k * edt_time

where edt_time is the sum of the EDT-MCP tool call durations taken from the transcript timestamps.
Run it on a quiet machine. Usage:
    edt_calibrate.py measure --pid <EDT javaw pid> --results <results/bp-v1/sonnet> [--rounds 3] [--calls 30]
    edt_calibrate.py apply --results <results/bp-v1/sonnet> --k <k>
"""
from __future__ import annotations

import argparse
import json
import random
import statistics
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

PREFIX = "mcp__edt-mcp__"
READ = ("read_", "get_", "search_", "find_", "list_")
SKIP = {"get_job_status", "get_tool_guide", "get_form_screenshot"}
WAIT_MAX = {"search_in_code": 25}
SLOTS = ("edt-mcp-only-2.30.1", "edt-mcp-2.30.1")


def _ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def transcript_calls(t: Path):
    """(tool, input, seconds) for every EDT-MCP call in one transcript."""
    pending = {}
    for line in open(t, encoding="utf-8"):
        e = json.loads(line)
        for x in (e.get("message") or {}).get("content") or []:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "tool_use" and x["name"].startswith(PREFIX):
                pending[x["id"]] = (x["name"][len(PREFIX):], x["input"], e["timestamp"])
            elif x.get("type") == "tool_result" and x.get("tool_use_id") in pending:
                name, inp, t0 = pending.pop(x["tool_use_id"])
                yield name, inp, (_ts(e["timestamp"]) - _ts(t0)).total_seconds(), bool(x.get("is_error"))


class Client:
    def __init__(self, url: str):
        self.url, self.sid, self.n = url, None, 0
        self.call_raw("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                     "clientInfo": {"name": "edt-calibrate", "version": "1"}})

    def call_raw(self, method: str, params: dict) -> dict:
        self.n += 1
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.sid:
            h["Mcp-Session-Id"] = self.sid
        body = json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}).encode()
        with urllib.request.urlopen(urllib.request.Request(self.url, body, h), timeout=900) as r:
            text = r.read().decode("utf-8")
            self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        if "data:" in text:
            text = [x[5:] for x in text.splitlines() if x.startswith("data:")][-1]
        return json.loads(text)

    def tool(self, name: str, args: dict) -> str:
        r = self.call_raw("tools/call", {"name": name, "arguments": args})
        return json.dumps(r.get("result") or r.get("error"), ensure_ascii=False)


def replay(c: Client, calls: list) -> float:
    t0 = time.perf_counter()
    for name, args in calls:
        out = c.tool(name, args)
        job = None
        if '"jobId"' in out:
            try:
                job = json.loads(json.loads(out)["content"][0]["text"]).get("jobId")
            except (ValueError, KeyError, IndexError, TypeError):
                job = None
        while job:
            st = c.tool("get_job_status", {"jobId": job, "waitSeconds": 45})
            if not any(k in st for k in ('"running"', '"queued"', '"RUNNING"', '"QUEUED"')):
                break
    return time.perf_counter() - t0


def set_affinity(pid: int, mask: int) -> None:
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"(Get-Process -Id {pid}).ProcessorAffinity = [IntPtr]{mask}"], check=True, capture_output=True)


def measure(a) -> None:
    calls = []
    for slot in SLOTS:
        for t in sorted((Path(a.results) / slot).glob("*/run*/transcript.jsonl")):
            for name, inp, _secs, err in transcript_calls(t):
                if err or name in SKIP or not name.startswith(READ):
                    continue
                args = dict(inp)
                if name in WAIT_MAX:
                    args["waitSeconds"] = WAIT_MAX[name]
                else:
                    args.pop("waitSeconds", None)
                calls.append((name, args))
    random.Random(1).shuffle(calls)
    calls = calls[: a.calls]
    c = Client(a.url)
    masks = {"E": int(a.e_mask, 16), "all": int(a.all_mask, 16)}
    res = {"E": [], "all": []}
    set_affinity(a.pid, masks["all"])
    replay(c, calls[:5])  # warm the caches once, outside the measurement
    for r in range(a.rounds):
        for side in (("E", "all") if r % 2 == 0 else ("all", "E")):
            set_affinity(a.pid, masks[side])
            time.sleep(5)
            secs = replay(c, calls)
            res[side].append(round(secs, 1))
            print(f"round {r + 1} {side}: {secs:.1f} s for {len(calls)} calls", flush=True)
    set_affinity(a.pid, masks["E"])
    k = statistics.median(res["all"]) / statistics.median(res["E"])
    out = {"k": round(k, 3), "calls": len(calls), "rounds": res, "e_mask": a.e_mask, "all_mask": a.all_mask,
           "measured_at": datetime.now().isoformat(timespec="seconds")}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out))


def apply(a) -> None:
    for slot in SLOTS:
        rows = []
        for t in sorted((Path(a.results) / slot).glob("*/run*/transcript.jsonl")):
            meta = json.loads((t.parent / "meta.json").read_text(encoding="utf-8"))
            edt = sum(s for _n, _i, s, _e in transcript_calls(t))
            rows.append((meta["wall_s"], edt, meta["wall_s"] - edt + a.k * edt))
        if rows:
            print(f"{slot}: {len(rows)} sessions, median wall {statistics.median(r[0] for r in rows):.0f} s, "
                  f"median EDT share {statistics.median(r[1] for r in rows):.0f} s, "
                  f"median corrected {statistics.median(r[2] for r in rows):.0f} s (k={a.k})")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure")
    m.add_argument("--pid", type=int, required=True)
    m.add_argument("--results", required=True)
    m.add_argument("--url", default="http://127.0.0.1:8790/mcp")
    m.add_argument("--e-mask", default="FF000")
    m.add_argument("--all-mask", default="FFFFF")
    m.add_argument("--rounds", type=int, default=3)
    m.add_argument("--calls", type=int, default=30)
    m.add_argument("--out", default="edt-calibration.json")
    ap = sub.add_parser("apply")
    ap.add_argument("--results", required=True)
    ap.add_argument("--k", type=float, required=True)
    a = p.parse_args()
    measure(a) if a.cmd == "measure" else apply(a)


if __name__ == "__main__":
    main()
