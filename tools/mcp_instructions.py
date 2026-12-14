"""stdio shim between an MCP client and a server: adds routing instructions to the server's `initialize` answer
(the `instructions` field of MCP). Used for the bench's "+plus" variants, which test whether a short task-to-tool
route given at connection helps the agent; the server itself is not changed.

    python mcp_instructions.py <instructions file> <server command...>
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading

init_ids: set = set()


def pump_in(proc: subprocess.Popen) -> None:
    for raw in sys.stdin.buffer:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and msg.get("method") == "initialize" and "id" in msg:
            init_ids.add(json.dumps(msg["id"]))
        proc.stdin.write(raw)
        proc.stdin.flush()
    proc.stdin.close()


def main() -> int:
    text = open(sys.argv[1], encoding="utf-8").read().strip()
    proc = subprocess.Popen(sys.argv[2:], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    threading.Thread(target=pump_in, args=(proc,), daemon=True).start()
    for raw in proc.stdout:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and json.dumps(msg.get("id")) in init_ids and isinstance(msg.get("result"), dict):
            own = (msg["result"].get("instructions") or "").strip()
            msg["result"]["instructions"] = f"{text}\n\n{own}" if own else text
            raw = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
