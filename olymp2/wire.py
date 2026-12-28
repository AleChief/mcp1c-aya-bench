"""Calls to an MCP: the whole reply as text and the pages of a cursor. Also puts the bench of the repository on the path."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from bench import serverprobe as sp  # noqa: E402

MASK = os.environ.get("OLYMP2_MASK", "3F000")   # logical processors of the MCP (hex): 12-17, six E-cores of an i7-12700H


def text_of(r):
    t = r.text or ""
    if r.structured and not isinstance(sp._json(t), (dict, list)):
        t = json.dumps(r.structured, ensure_ascii=False) + "\n" + t
    return t


def call_paged(c, server, tool, args):
    """unica pages by cursor; the others answer in one call."""
    r = c.call(tool, args, timeout=900); n = 1; parts = [text_of(r)]
    while server == "unica" and r.ok and r.structured and n < 30:
        cur = sp._unica_cursor(r.structured)
        if not cur:
            break
        r = c.call(tool, {**args, "cursor": cur}, timeout=900); n += 1; parts.append(text_of(r))
    return r, "\n".join(parts), n


def clip(t):
    """head and tail of a reply: warnings and totals often come last"""
    return t if len(t) <= 4000 else t[:2000] + "\n...\n" + t[-2000:]
