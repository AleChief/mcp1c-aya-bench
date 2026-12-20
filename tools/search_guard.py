"""PreToolUse hook of the bench for servers that ship no guard of their own: search over the configuration dump goes
to the MCP server. Grep and Glob inside the workspace and shell commands that search or list files are denied with a
hint naming the server's tools; Read stays allowed (the agent reads and edits the file the server pointed to).

    python search_guard.py <server>        (the hook event comes on stdin as JSON)
"""
from __future__ import annotations

import json
import os
import re
import sys

HINTS = {
    "feenlace": "search_code (mode exact - подстрока, regex - шаблон, smart - по смыслу; фильтр по виду метаданных и "
                "модулю), get_object_structure (состав объекта), metadata_summary и get_metadata_tree (метаданные). "
                "Найденный файл читай через Read.",
    "rlm": "rlm_start, затем rlm_execute (поиск по индексу методов, вызывающие, код метода; помощники find_callers, "
           "find_definition, read_procedure).",
    "unica": "unica.search (role: symbol - определения и упоминания, text - текст) и unica.view (узел метаданных, "
             "ветви Caller и Callee метода).",
    "edt-mcp": "search_in_code (текст и шаблон по модулям), get_method_call_hierarchy (вызывающие и вызываемые), "
               "get_metadata_details (состав объекта), get_event_subscriptions.",
}
SHELL_SEARCH = re.compile(r"(?i)(?:^|[\s|;&(`])(?:grep|egrep|fgrep|rg|ag|ack|findstr|find|select-string|sls|"
                          r"get-childitem|gci|dir|ls|tree)(?:\.exe)?(?=\s|$|[|;&)])")


def decide(event: dict, server: str) -> str | None:
    """The deny reason for this tool call, or None to let it run."""
    tool = event.get("tool_name", "")
    args = event.get("tool_input") or {}
    cwd = os.path.normcase(os.path.abspath(event.get("cwd") or os.getcwd()))
    if tool in ("Grep", "Glob"):
        target = os.path.normcase(os.path.abspath(os.path.join(cwd, args.get("path") or ".")))
        blocked = target == cwd or target.startswith(cwd + os.sep)
    elif tool in ("Bash", "PowerShell"):
        blocked = bool(SHELL_SEARCH.search(args.get("command") or ""))
    else:
        blocked = False
    if not blocked:
        return None
    return f"Поиск по выгрузке конфигурации идёт через MCP-сервер {server}: {HINTS.get(server, 'его инструменты')}"


def main() -> int:
    server = sys.argv[1] if len(sys.argv) > 1 else "mcp"
    reason = decide(json.load(sys.stdin), server)
    if reason:
        # ASCII-escaped JSON: the hook's stdout encoding differs between consoles
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": reason}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
