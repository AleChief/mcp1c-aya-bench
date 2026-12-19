"""One agent session: Claude Code headless (`claude -p`) with a given model and toolset.

Adapted from prism-edt-agent/stand/agent.py (MIT). The client is described by clients/claude-code.yaml;
other clients (Codex CLI, OpenCode) plug in with the same run_session() contract.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from collections import Counter
from pathlib import Path

# Claude Code built-in tools. A toolset enables a subset; everything else is disallowed.
BUILTIN_ALL = [
    "Bash", "PowerShell", "Read", "Edit", "Write", "NotebookEdit", "Glob", "Grep", "WebFetch", "WebSearch",
    "Agent", "Task", "TodoWrite", "Skill", "CronCreate", "CronDelete", "CronList", "DesignSync", "EnterWorktree",
    "ExitWorktree", "ListAgents", "Monitor", "PushNotification", "RemoteTrigger", "ReportFindings", "ScheduleWakeup",
    "SendMessage", "TaskStop", "ToolSearch", "Workflow", "McpTaskCheck", "EnterPlanMode", "ExitPlanMode",
    "AskUserQuestion", "LSP",
]


def mcp_config(servers: dict[str, dict], path: Path) -> Path:
    """servers: alias -> {"command": [...], "cwd": ..., "env": {...}} or {"url": ...}."""
    out = {}
    for alias, s in servers.items():
        if "url" in s:
            out[alias] = {"type": "http", "url": s["url"]}
        else:
            cmd = s["command"]
            out[alias] = {"command": cmd[0], "args": cmd[1:], "env": s.get("env", {})}
            if s.get("cwd"):
                out[alias]["cwd"] = s["cwd"]
    path.write_text(json.dumps({"mcpServers": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def claude_command(model: str, mcp_path: Path, builtins: list[str], server_aliases: list[str],
                   slash_commands: bool = False, setup: dict | None = None) -> list[str]:
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("claude not found in PATH: install Claude Code CLI")
    # ToolSearch is on by default for users: Claude Code defers MCP tools behind it, so it stays in every toolset
    setup = setup or {}
    if setup.get("plugins") or setup.get("skills"):
        # a plugin brings skills: they need the Skill tool, and slash commands stay on or no skill is loaded
        builtins, slash_commands = [*builtins, "Skill"], True
    builtins = list(dict.fromkeys([*builtins, "ToolSearch"]))
    extra = [x for p in setup.get("plugins", []) for x in ("--plugin-dir", p)]
    if setup.get("rules_file"):
        extra += ["--append-system-prompt-file", setup["rules_file"]]
    if setup.get("settings_file"):
        extra += ["--settings", setup["settings_file"]]
    allowed = builtins + [f"mcp__{a}" for a in server_aliases]
    disallowed = [t for t in BUILTIN_ALL if t not in builtins]
    # --disable-slash-commands also switches off skills: only the skills toolset runs without it
    cmd = [exe, "-p", "--setting-sources", "project", *([] if slash_commands else ["--disable-slash-commands"]),
           *extra, "--model", model,
           "--mcp-config", str(mcp_path), "--strict-mcp-config",
           "--allowedTools", ",".join(allowed), "--disallowedTools", ",".join(disallowed),
           "--permission-mode", "acceptEdits",
           "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    return ["cmd", "/c", *cmd] if exe.lower().endswith((".cmd", ".bat")) else cmd


def subscription_env() -> dict:
    """Subscription login: an ANTHROPIC_* key in the environment would silently take precedence.
    Background tasks are off: a background shell that ends after the answer starts a second turn, and its short
    result would replace the answer.
    CLAUDE.md files are off: --setting-sources project still loads the user's own ~/.claude/CLAUDE.md."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ANTHROPIC_")}
    env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] = "1"
    env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    # with --mcp-config, -p waits for still-pending servers up to this startup timeout (default 30 s) before the first
    # turn; a Python server's cold start under two parallel runners came close to that and some sessions began without it
    env["MCP_TIMEOUT"] = "60000"
    # the client must not update itself in the middle of a series: its version is part of what is measured
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def parse_transcript(lines: list[str]) -> dict:
    calls: list[tuple[str, str]] = []
    errors = 0
    result: dict = {}
    answers: list[str] = []
    texts: list[str] = []      # the assistant's own text blocks, in order
    models: Counter = Counter()
    not_connected: list[str] = []
    client_version = None
    for line in lines:
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            client_version = ev.get("claude_code_version")
            not_connected = [f'{m.get("name")}: {m.get("status")}' for m in ev.get("mcp_servers") or []
                             if m.get("status") != "connected"]
        if ev.get("type") == "assistant":
            models[msg.get("model") or "?"] += 1
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "text" and block.get("text"):
                    texts.append(block["text"])
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    calls.append((block.get("name", ""), json.dumps(block.get("input"), ensure_ascii=False, sort_keys=True)))
        elif ev.get("type") == "user":
            for block in msg.get("content") or []:
                if isinstance(block, dict) and block.get("type") == "tool_result" and block.get("is_error"):
                    errors += 1
        elif ev.get("type") == "result":
            result = ev
            if ev.get("result"):
                answers.append(ev["result"])
    usage = result.get("usage") or {}
    repeats = Counter(calls)
    answer = "\n\n".join(answers)  # more than one result: a later turn must not hide the answer
    # the agent may give the JSON in an earlier message and end with "the list is above": the final result then has
    # no JSON, and the checker would score an answer that was in fact given. Put the last earlier message with JSON
    # in front, so the final answer still wins when it has its own JSON.
    from .check import last_json
    earlier = None
    if answer and last_json(answer) is None:
        earlier = next((t for t in reversed(texts) if t.strip() not in answer and last_json(t) is not None), None)
        if earlier:
            answer = earlier + "\n\n" + answer
    return {
        "finished": bool(result),
        "is_error": result.get("is_error"),
        # set when the session ended on a failed API call (no network, overload, limit): not an answer to score
        "api_error": result.get("api_error") or (result.get("terminal_reason") == "api_error" or None),
        # MCP servers that were not connected when the session began ("failed", "pending"): the agent worked without them
        "mcp_not_connected": not_connected or None,
        "client_version": client_version,
        "answer": answer,
        "answer_from_earlier_message": bool(earlier) or None,
        "num_turns": result.get("num_turns"),
        "duration_ms": result.get("duration_ms"),
        "cost_usd_reported": result.get("total_cost_usd"),
        "input_tokens": usage.get("input_tokens"),
        "cache_read_tokens": usage.get("cache_read_input_tokens"),
        "cache_write_tokens": usage.get("cache_creation_input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "tool_calls": len(calls),
        "tool_errors": errors,
        "tool_calls_by_name": dict(Counter(n for n, _ in calls).most_common()),
        "max_identical_calls": max(repeats.values()) if repeats else 0,
        "answered_by": dict(models),
    }


def _kill_tree(proc: subprocess.Popen) -> None:
    """End the client with everything it started: through npm it is cmd.exe, then node, then the MCP servers."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    if proc.poll() is None:
        proc.kill()


def _feed(pipe, data: bytes) -> None:
    try:
        pipe.write(data)
        pipe.close()
    except OSError:
        pass   # the client exited before reading the prompt: its exit code and stderr say why


def run_session(prompt: str, model: str, servers: dict[str, dict], builtins: list[str], workdir: Path, out: Path,
                timeout_s: int, slash_commands: bool = False, setup: dict | None = None,
                extra_env: dict | None = None) -> dict:
    """Run one session in `workdir` (the agent's cwd, e.g. a fresh copy of the dump); save artefacts to `out`.
    ``extra_env``: secrets of this slot's servers, passed by the client to its stdio servers; never saved."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompt.txt").write_text(prompt, encoding="utf-8")
    cmd = claude_command(model, mcp_config(servers, out / "mcp.json"), builtins, list(servers), slash_commands, setup)
    started, timed_out, rc = time.time(), False, None
    # output goes to files, not pipes: a process the kill missed must not hold the session open through an inherited
    # pipe, and the budget is enforced on the whole process tree (a .cmd client is cmd.exe -> node -> servers)
    raw_out, raw_err = out / ".stdout.part", out / ".stderr.part"
    with open(raw_out, "wb") as fo, open(raw_err, "wb") as fe:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=fo, stderr=fe, cwd=workdir,
                                env={**subscription_env(), **(extra_env or {})},
                                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        threading.Thread(target=_feed, args=(proc.stdin, prompt.encode("utf-8")), daemon=True).start()
        try:
            rc = proc.wait(timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
            try:
                proc.wait(30)
            except subprocess.TimeoutExpired:
                pass
        except BaseException:   # Ctrl+C or an error in the runner: no client is left running
            _kill_tree(proc)
            raise
    stdout, stderr = raw_out.read_bytes(), raw_err.read_bytes()
    for f in (raw_out, raw_err):
        try:
            f.unlink()
        except OSError:
            pass   # still held by a process outside the tree
    text = stdout.decode("utf-8", "replace")
    (out / "transcript.jsonl").write_text(text, encoding="utf-8")
    if stderr:
        (out / "stderr.txt").write_text(stderr.decode("utf-8", "replace"), encoding="utf-8")
    meta = {"model": model, "exit_code": rc, "timed_out": timed_out, "wall_s": round(time.time() - started, 1),
            "readme_setup": sorted(setup or {}), **parse_transcript(text.splitlines())}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return meta
