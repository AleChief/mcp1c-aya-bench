"""Minimal MCP client: stdio and streamable HTTP, with per-call timing and timeouts.

Only what the benchmark needs: initialize, tools/list, tools/call. Server-to-client requests
(roots/list, ping) are answered with empty results so servers do not stall.
"""

from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass, field

PROTOCOL = "2025-06-18"
CLIENT_INFO = {"name": "mcp-bench-1c", "version": "0.1"}


class McpError(RuntimeError):
    pass


@dataclass
class CallResult:
    seconds: float
    text: str = ""
    is_error: bool = False
    timed_out: bool = False
    protocol_error: str | None = None
    structured: dict | None = None
    raw_bytes: int = 0
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def ok(self) -> bool:
        return not (self.is_error or self.timed_out or self.protocol_error)


def _result_from(msg: dict | None, seconds: float) -> CallResult:
    if msg is None:
        return CallResult(seconds, timed_out=True)
    raw_bytes = len(json.dumps(msg, ensure_ascii=False).encode("utf-8"))
    if "error" in msg:
        return CallResult(seconds, protocol_error=json.dumps(msg["error"], ensure_ascii=False), raw_bytes=raw_bytes, raw=msg)
    res = msg.get("result") or {}
    # a text block, or an embedded text resource (EDT-MCP returns its Markdown that way)
    text = "\n".join(c.get("text") or (c.get("resource") or {}).get("text") or ""
                     for c in res.get("content", []) if isinstance(c, dict))
    return CallResult(seconds, text=text, is_error=bool(res.get("isError")), structured=res.get("structuredContent"),
                      raw_bytes=raw_bytes, raw=msg)


class Client:
    def initialize(self) -> dict:
        resp = self.request("initialize", {"protocolVersion": PROTOCOL, "capabilities": {"roots": {}}, "clientInfo": CLIENT_INFO},
                            timeout=300)
        if resp is None or "error" in resp:
            raise McpError(f"initialize failed: {resp}")
        self.notify("notifications/initialized")
        self.server_info = resp.get("result", {})
        return self.server_info

    def list_tools(self, timeout: float = 120) -> list[dict]:
        tools, cursor = [], None
        while True:
            resp = self.request("tools/list", {"cursor": cursor} if cursor else {}, timeout=timeout)
            if resp is None or "error" in resp:
                raise McpError(f"tools/list failed: {resp}")
            tools += resp["result"].get("tools", [])
            cursor = resp["result"].get("nextCursor")
            if not cursor:
                return tools

    def call(self, tool: str, args: dict, timeout: float = 600) -> CallResult:
        t0 = time.perf_counter()
        resp = self.request("tools/call", {"name": tool, "arguments": args}, timeout=timeout)
        return _result_from(resp, time.perf_counter() - t0)

    # transport-specific
    def request(self, method: str, params: dict, timeout: float) -> dict | None:
        raise NotImplementedError

    def notify(self, method: str, params: dict | None = None) -> None:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class StdioClient(Client):
    def __init__(self, cmd: list[str], cwd: str | None = None, env: dict | None = None, stderr_path: str | None = None):
        self._stderr = open(stderr_path, "ab") if stderr_path else subprocess.DEVNULL
        self.proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **(env or {})}, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self._stderr)
        self._id = 0
        self._lock = threading.Lock()
        self._waiters: dict[int, queue.Queue] = {}
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _send(self, msg: dict) -> None:
        data = (json.dumps(msg, ensure_ascii=False) + "\n").encode("utf-8")
        with self._lock:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()

    def _read_loop(self) -> None:
        for line in self.proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if "method" in msg and "id" in msg:  # server -> client request
                result = {"roots": []} if msg["method"] == "roots/list" else {}
                try:
                    self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
                except OSError:
                    return
                continue
            q = self._waiters.get(msg.get("id"))
            if q is not None:
                q.put(msg)
        for q in list(self._waiters.values()):
            q.put(None)

    def request(self, method, params, timeout):
        with self._lock:
            self._id += 1
            rid = self._id
        q: queue.Queue = queue.Queue()
        self._waiters[rid] = q
        try:
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            try:
                return q.get(timeout=timeout)
            except queue.Empty:
                try:
                    self._send({"jsonrpc": "2.0", "method": "notifications/cancelled",
                                "params": {"requestId": rid, "reason": "benchmark timeout"}})
                except OSError:
                    pass
                return None
        finally:
            self._waiters.pop(rid, None)

    def notify(self, method, params=None):
        self._send({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(15)
        except Exception:
            self.proc.kill()
        if self._stderr is not subprocess.DEVNULL:
            self._stderr.close()


class HttpClient(Client):
    def __init__(self, url: str):
        self.url = url
        self.sid: str | None = None
        self._id = 0
        self._lock = threading.Lock()

    def _post(self, payload: dict, timeout: float) -> dict | None:
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers["Mcp-Session-Id"] = self.sid
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode("utf-8"), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read().decode("utf-8")
                self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        except TimeoutError:
            return None
        except OSError as exc:  # urllib wraps socket timeouts
            if "timed out" in str(exc):
                return None
            raise
        if not body.strip():
            return {}
        if body.lstrip().startswith("{"):
            return json.loads(body)
        msg = None
        for line in body.splitlines():
            if line.startswith("data:") and line[5:].strip():
                m = json.loads(line[5:].strip())
                if "id" in m and ("result" in m or "error" in m):
                    msg = m
        return msg

    def request(self, method, params, timeout):
        with self._lock:
            self._id += 1
            rid = self._id
        return self._post({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, timeout)

    def notify(self, method, params=None):
        try:
            self._post({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})}, 30)
        except Exception:
            pass

    def close(self):
        if not self.sid:
            return
        req = urllib.request.Request(self.url, method="DELETE", headers={"Mcp-Session-Id": self.sid})
        try:
            urllib.request.urlopen(req, timeout=10).close()
        except Exception:
            pass


def connect(entry: dict):
    """A client for a server entry of env.Server.mcp_entry(): HTTP when it names a url, else a stdio process."""
    if "url" in entry:
        return HttpClient(entry["url"])
    return StdioClient(entry["command"], cwd=entry["cwd"], env=entry["env"])
