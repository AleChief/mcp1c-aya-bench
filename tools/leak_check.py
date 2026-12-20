"""Leak check for commits and pull requests: local paths, e-mail addresses, tokens and a private list of names.

    python tools/leak_check.py --diff origin/main     # changes of the current branch
    python tools/leak_check.py --all                  # every tracked file
    python tools/leak_check.py --history              # every blob in the whole history

The private list (one name per line, '#' comments) is read from LEAK_NAMES_FILE or from `private_names` in
machine.yaml; it is never committed. Hits on private names are reported by number, not by text.
Exit code 1 if anything is found.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RULES = [
    # any absolute path except the documented placeholders C:/bench/... and C:/dumps/...
    ("local-path", re.compile(r"(?i)(?<![\w])(?:[a-z]:[\\/]|/[a-z]/)(?!(?:bench|dumps|path)\b)[\w.$-]+[\\/]")),
    # GitHub no-reply addresses (author stubs, the committer of web merges) are public by design
    ("e-mail", re.compile(r"(?i)\b(?!noreply@github\.com\b)[\w.+-]+@(?!users\.noreply\.github\.com\b|localhost\b|example\.(?:com|org)\b)[\w-]+\.[\w.-]+")),
    ("token", re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|KGAT_[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{16})")),
]
SKIP_SUFFIXES = {".png", ".jpg", ".gif", ".zip", ".gz", ".exe", ".dll"}
# pictures embedded in HTML are binary like the skipped files; their base64 text matches the path rule by chance
DATA_URI = re.compile(r"data:[\w/+.-]+;base64,[A-Za-z0-9+/=]+")


def private_names() -> list[str]:
    path = os.environ.get("LEAK_NAMES_FILE")
    if not path and (ROOT / "machine.yaml").exists():
        m = re.search(r"^private_names:\s*(\S+)", (ROOT / "machine.yaml").read_text(encoding="utf-8"), re.M)
        path = m.group(1) if m else None
    if not path or not Path(path).exists():
        return []
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8-sig").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


def scan_text(name: str, text: str, names: list[str]) -> list[str]:
    hits = []
    low_names = [(i, n.lower()) for i, n in enumerate(names, 1)]
    for no, line in enumerate(text.splitlines(), 1):
        line = DATA_URI.sub("data:;base64,", line)
        for rule, rx in RULES:
            if rx.search(line):
                hits.append(f"{name}:{no}: {rule}")
        low = line.lower()
        for i, n in low_names:
            if n in low:
                hits.append(f"{name}:{no}: private-name #{i}")
    return hits


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, encoding="utf-8").stdout


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--diff", metavar="BASE")
    g.add_argument("--all", action="store_true")
    g.add_argument("--history", action="store_true")
    g.add_argument("--files", nargs="+")
    a = ap.parse_args()
    names = private_names()
    if not names:
        print("warning: private names list not found (LEAK_NAMES_FILE / machine.yaml private_names)", file=sys.stderr)
    hits: list[str] = []
    if a.diff:
        for f in git("diff", "--name-only", "--diff-filter=AM", f"{a.diff}...HEAD").splitlines():
            added = [ln[1:] for ln in git("diff", f"{a.diff}...HEAD", "--", f).splitlines()
                     if ln.startswith("+") and not ln.startswith("+++")]
            hits += scan_text(f, "\n".join(added), names)
        hits += scan_text("commit-messages", git("log", "--format=%an <%ae>%n%B", f"{a.diff}..HEAD"), names)
    elif a.all or a.files:
        files = a.files or git("ls-files").splitlines()
        for f in files:
            p = ROOT / f
            if p.suffix.lower() in SKIP_SUFFIXES or not p.is_file():
                continue
            hits += scan_text(f, p.read_text(encoding="utf-8", errors="replace"), names)
    else:
        for line in git("rev-list", "--all", "--objects").splitlines():
            parts = line.split(" ", 1)
            if len(parts) == 2 and Path(parts[1]).suffix.lower() not in SKIP_SUFFIXES:
                blob = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-p", parts[0]], capture_output=True).stdout
                hits += scan_text(parts[1], blob.decode("utf-8", "replace"), names)
        hits += scan_text("commit-messages", git("log", "--all", "--format=%an <%ae> %cn <%ce>%n%B"), names)
    for h in hits:
        print(h)
    print(f"{len(hits)} finding(s)", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
