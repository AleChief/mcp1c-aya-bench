"""Client side of the COM worker (bench/infobase_worker.py) and result comparison for block 3."""

from __future__ import annotations

import json
import subprocess
from collections import Counter
from pathlib import Path

from . import env

WORKER = Path(__file__).with_name("infobase_worker.py")


class Infobase:
    """One worker = one 1C licence. Use as a context manager."""

    def __init__(self, config_id: str):
        mach = env.machine()
        cfg = env.manifest("configs", config_id)
        ib = cfg["infobase"]
        path = env.config_paths(config_id)["infobase"]
        self.conn = f'File="{path}";Usr="{ib["user"]}";'
        self.bin = mach["platforms"][str(ib["platform"])]
        self.python = mach["python_com"]
        self.proc = None

    def __enter__(self):
        self.proc = subprocess.Popen([self.python, "-I", str(WORKER), self.bin, self.conn], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        first = self.proc.stdout.readline()
        if not first:
            raise RuntimeError("worker did not start: " + self.proc.stderr.read()[-2000:])
        return self

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.stdin.close()
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    def call(self, op: str, **kw) -> dict:
        self.proc.stdin.write(json.dumps({"op": op, **kw}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("worker died: " + self.proc.stderr.read()[-2000:])
        return json.loads(line)

    def query(self, text: str, max_rows: int = 5000) -> dict:
        return self.call("query", text=text, max_rows=max_rows)


def compare(expected: dict, got: dict) -> dict:
    """Columns by name (case-insensitive, order-free), rows as a multiset."""
    if not got.get("ok"):
        return {"passed": False, "reason": "query failed: " + str(got.get("error", ""))[:300]}
    e_cols = [c.lower() for c in expected["columns"]]
    g_cols = [c.lower() for c in got["columns"]]
    missing = [c for c in e_cols if c not in g_cols]
    if missing:
        return {"passed": False, "reason": f"missing columns {missing}", "extra_columns": [c for c in g_cols if c not in e_cols]}
    idx = [g_cols.index(c) for c in e_cols]
    exp = Counter(json.dumps(r, ensure_ascii=False) for r in expected["rows"])
    gotc = Counter(json.dumps([r[i] for i in idx], ensure_ascii=False) for r in got["rows"])
    extra_cols = [c for c in g_cols if c not in e_cols]
    same = exp == gotc and expected["count"] == got["count"]
    return {"passed": same and not extra_cols, "rows_expected": expected["count"], "rows_got": got["count"],
            "rows_missing": sum((exp - gotc).values()), "rows_extra": sum((gotc - exp).values()),
            "extra_columns": extra_cols}
