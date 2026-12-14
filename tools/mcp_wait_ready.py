"""stdio shim between an MCP client and feenlace: wait until the search index has opened instead of failing the call.

feenlace opens its on-disk index in the background after every start; until it is open, index tools answer
"search index is building, please retry". The bench starts a fresh server for every session, so each session would
spend its first tool calls on that refusal, and in some sessions the agent stops retrying before the index opens.
The shim repeats such a call every RETRY_S seconds, up to WAIT_S, and returns the first answer that is not the refusal. The wait counts in the session time.
Usage: mcp_wait_ready.py <server command...>
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading

MARK = "search index is building"
RETRY_S = 1.0
WAIT_S = 300

lock = threading.Lock()
calls: dict = {}    # client request id (json) -> [raw request, retries]


def to_server(proc: subprocess.Popen, data: bytes) -> None:
    with lock:
        proc.stdin.write(data)
        proc.stdin.flush()


def pump_in(proc: subprocess.Popen) -> None:
    for raw in sys.stdin.buffer:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and msg.get("method") == "tools/call" and "id" in msg:
            calls[json.dumps(msg["id"])] = [raw, 0]
        to_server(proc, raw)
    proc.stdin.close()


def refused(msg: dict) -> bool:
    res = msg.get("result")
    if not isinstance(res, dict):
        return False
    return any(MARK in (c.get("text") or "") for c in res.get("content") or [] if isinstance(c, dict))


def main() -> int:
    proc = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    threading.Thread(target=pump_in, args=(proc,), daemon=True).start()
    for raw in proc.stdout:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and "id" in msg and "method" not in msg:
            key = json.dumps(msg["id"])
            entry = calls.get(key)
            if entry and refused(msg) and entry[1] * RETRY_S < WAIT_S:
                entry[1] += 1
                threading.Timer(RETRY_S, to_server, args=(proc, entry[0])).start()
                continue
            calls.pop(key, None)
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
