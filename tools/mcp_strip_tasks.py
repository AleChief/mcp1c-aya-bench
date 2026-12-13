"""stdio shim between an MCP client and unica: what a client with working Tasks support would do.

Claude Code 2.1.346 (protocol 2026-07-28) declares `io.modelcontextprotocol/tasks` on server/discover and tools/list but
not on tools/call. unica then drops its compatibility tools `unica.task.*` from the list, yet answers a long call with a
receipt that points to `unica.task.result` (unica issue #3670), and the agent is stuck. The shim:
1. removes the client's Tasks declaration, so unica keeps `unica.task.*` in the list;
2. with --wait, for a read-only call answered with a receipt, collects the result itself with `unica.task.result`
   (up to WAIT_S) and returns it as the answer to the original call; past that the receipt goes through and the agent
   can poll with the now visible tool. Mutating calls (apply, run) always get the receipt, as unica intends.
   A poll answered with task_transport_failed (outcome retry) is repeated after RETRY_S instead of being passed on:
   unica gives it while the task is still queued, and an agent seeing it as the answer gives up on the call.
Usage: mcp_strip_tasks.py [--wait] <server command...>
Diagnostics: when the directory mcp_strip_tasks.log-dir exists next to this file, every message is summarised to
<dir>/<pid>.log.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

EXT = "io.modelcontextprotocol/tasks"
READ_TOOLS = {"unica.search", "unica.view", "unica.resolve", "unica.docs", "unica.check", "unica.diff"}
WAIT_S = 300
RETRY_S = 1.0

lock = threading.Lock()
calls: dict = {}    # client request id (json) -> (tool name, _meta of the call)
polls: dict = {}    # shim request id -> (client request id, started, _meta)
seq = [0]

_LOGDIR = Path(__file__).with_suffix(".log-dir")
_log = open(_LOGDIR / f"{os.getpid()}.log", "a", encoding="utf-8") if _LOGDIR.is_dir() else None


def note(direction: str, msg) -> None:
    if not _log or not isinstance(msg, dict):
        return
    p = msg.get("params") or {}
    res = json.dumps(msg.get("result") or msg.get("error") or "", ensure_ascii=False)
    args = json.dumps(p.get("arguments"), ensure_ascii=False)[:120] if p.get("arguments") else ""
    _log.write(f"{time.time():.3f} {direction} id={msg.get('id')} method={msg.get('method')} tool={p.get('name')} "
               f"args={args} result={res[:200]}\n")
    _log.flush()


def strip(msg):
    if isinstance(msg, list):
        return [strip(m) for m in msg]
    params = msg.get("params") if isinstance(msg, dict) else None
    if not isinstance(params, dict):
        return msg
    for c in (params.get("capabilities"), (params.get("_meta") or {}).get("io.modelcontextprotocol/clientCapabilities")):
        if isinstance(c, dict):
            c.pop("tasks", None)
            if isinstance(c.get("extensions"), dict):
                c["extensions"].pop(EXT, None)
    return msg


def to_server(proc: subprocess.Popen, data: bytes) -> None:
    with lock:
        proc.stdin.write(data)
        proc.stdin.flush()


def to_client(data: bytes) -> None:
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def dump(msg) -> bytes:
    return (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")


def transport_retry(msg: dict) -> bool:
    """unica answers a poll with task_transport_failed/retry while the task is still queued; the shim retries it."""
    for c in (msg.get("result") or {}).get("content") or []:
        if isinstance(c, dict) and "task_transport_failed" in (c.get("text") or "") and '"retry"' in c.get("text"):
            return True
    return False


def receipt_task(msg: dict) -> str | None:
    st = (msg.get("result") or {}).get("structuredContent") or {}
    task = (st.get("data") or {}).get("task") or {}
    nxt = (st.get("next") or [{}])[0]
    if task.get("status") in ("queued", "working") and nxt.get("tool") == "unica.task.result":
        return task.get("taskId")
    return None


def pump_in(proc: subprocess.Popen, wait: bool) -> None:
    for raw in sys.stdin.buffer:
        try:
            msg = strip(json.loads(raw))
        except ValueError:
            to_server(proc, raw)
            continue
        note("c>s", msg)
        if wait and isinstance(msg, dict) and msg.get("method") == "tools/call" and "id" in msg:
            p = msg.get("params") or {}
            meta = {k: v for k, v in (p.get("_meta") or {}).items() if k.startswith("io.modelcontextprotocol/")}
            calls[json.dumps(msg["id"])] = (p.get("name"), meta)
        to_server(proc, dump(msg))
    proc.stdin.close()


def poll(proc: subprocess.Popen, client_id, started: float, meta: dict, task_id: str, delay: float = 0.0) -> None:
    if delay:
        threading.Timer(delay, poll, args=(proc, client_id, started, meta, task_id)).start()
        return
    seq[0] += 1
    sid = f"shim-poll-{seq[0]}"
    polls[sid] = (client_id, started, meta, task_id)
    req = {"jsonrpc": "2.0", "id": sid, "method": "tools/call",
           "params": {"name": "unica.task.result", "arguments": {"taskId": task_id, "waitMs": 7000},
                      **({"_meta": meta} if meta else {})}}
    note("poll", req)
    to_server(proc, dump(req))


def main() -> int:
    args = sys.argv[1:]
    wait = bool(args) and args[0] == "--wait"
    proc = subprocess.Popen(args[1:] if wait else args, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    threading.Thread(target=pump_in, args=(proc, wait), daemon=True).start()
    for raw in proc.stdout:
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        note("s>c", msg)
        if not wait or not isinstance(msg, dict) or "id" not in msg or "method" in msg:
            to_client(raw)
            continue
        if isinstance(msg["id"], str) and msg["id"] in polls:
            client_id, started, meta, polled = polls.pop(msg["id"])
            task_id = receipt_task(msg)
            if task_id and time.time() - started < WAIT_S:
                poll(proc, client_id, started, meta, task_id)
            elif transport_retry(msg) and time.time() - started < WAIT_S:
                poll(proc, client_id, started, meta, polled, delay=RETRY_S)
            else:
                msg["id"] = client_id
                to_client(dump(msg))
            continue
        name, meta = calls.pop(json.dumps(msg["id"]), (None, {}))
        task_id = receipt_task(msg) if name in READ_TOOLS else None
        if task_id:
            poll(proc, msg["id"], time.time(), meta, task_id)
        else:
            to_client(raw)
    return proc.wait()


if __name__ == "__main__":
    sys.exit(main())
