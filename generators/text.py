"""Ground truth for text search over BSL modules.

Two independent oracles: a byte-level Python scan (BOM stripped, lines split on CRLF or LF) and ripgrep.
They must agree; a mismatch means the pattern is not portable between the two regex engines and the task is invalid.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

BOM = b"\xef\xbb\xbf"


def bsl_files(root: Path) -> list[Path]:
    return sorted(Path(root).rglob("*.bsl"))


def python_count(root: Path, pattern: str, literal: bool = False, ignore_case: bool = False) -> dict:
    rx = re.compile(re.escape(pattern) if literal else pattern, re.IGNORECASE if ignore_case else 0)
    lines = files = 0
    for f in bsl_files(root):
        data = f.read_bytes()
        if data.startswith(BOM):
            data = data[len(BOM):]
        text = data.decode("utf-8", "replace")
        # a lone CR is not a line break (as in ripgrep and editors); it occurs in real dumps
        n = sum(1 for line in re.split(r"\r\n|\n", text) if rx.search(line))
        if n:
            lines += n
            files += 1
    return {"lines": lines, "files": files}


def rg_count(root: Path, pattern: str, literal: bool = False, ignore_case: bool = False, rg: str = "rg",
             threads: int = 4) -> dict:
    cmd = [rg, "--count", "--no-messages", "--crlf", "-g", "*.bsl", "-j", str(threads)]
    if literal:
        cmd.append("-F")
    if ignore_case:
        cmd.append("-i")
    cmd += ["-e", pattern, str(root)]
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8").stdout
    lines = files = 0
    for row in out.splitlines():
        n = row.rsplit(":", 1)[-1]
        if n.isdigit():
            lines += int(n)
            files += 1
    return {"lines": lines, "files": files}


def count(root: Path, pattern: str, literal: bool = False, ignore_case: bool = False, rg: str = "rg") -> dict:
    a = python_count(root, pattern, literal, ignore_case)
    b = rg_count(root, pattern, literal, ignore_case, rg)
    if a != b:
        raise ValueError(f"oracles disagree for {pattern!r}: python={a} rg={b}")
    return a
