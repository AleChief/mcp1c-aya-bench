"""BSL oracles: procedures of a module and callers of an exported common-module method.

Callers are found in three forms (BSL is case-insensitive):
  1. qualified call       Module.Method(
  2. via ОбщийМодуль       ОбщегоНазначения.ОбщийМодуль("Module").Method(   (any wrapper ending with ОбщийМодуль)
  3. via a variable        Var = <...>ОбщийМодуль("Module");  ...  Var.Method(
     the variable is looked up in the same procedure and among module-level assignments;
plus unqualified calls inside the module itself. Comments and string literals are masked before matching.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

BOM = "﻿"
HEADER = re.compile(r"^\s*(?:Асинх\s+|Async\s+)?(Процедура|Функция|Procedure|Function)\s+([\wА-Яа-яЁё]+)\s*\(([^)]*)\)?\s*(Экспорт|Export)?",
                    re.IGNORECASE)
FOOTER = re.compile(r"^\s*(КонецПроцедуры|КонецФункции|EndProcedure|EndFunction)\b", re.IGNORECASE)
IDENT = r"[\wА-Яа-яЁё]+"
# the module factory of the standard subsystems: ОбщийМодуль("X") in Russian code, CommonModule("X") in English code
FACTORY = r"(?:ОбщийМодуль|CommonModule)"
FACTORY_CALL = re.compile(rf"{FACTORY}\s*\(\s*\"([^\"]+)\"\s*\)", re.I)


@dataclass
class Proc:
    name: str
    start: int  # 1-based line of the header
    end: int
    export: bool


def mask_line(line: str, in_string: bool) -> tuple[str, bool]:
    """Replace string contents with spaces (keeping the quotes) and drop // comments. Multi-line strings continue
    on lines starting with '|'."""
    out, i, n = [], 0, len(line)
    if in_string:
        stripped = line.lstrip()
        if not stripped.startswith("|"):
            in_string = False  # malformed; recover
        else:
            out.append(line[: len(line) - len(stripped)] + "|")
            i = len(line) - len(stripped) + 1
    while i < n:
        ch = line[i]
        if in_string:
            if ch == '"':
                if i + 1 < n and line[i + 1] == '"':
                    out.append("  ")
                    i += 2
                    continue
                in_string = False
                out.append('"')
            else:
                out.append(" ")
            i += 1
            continue
        if ch == '"':
            in_string = True
            out.append('"')
        elif ch == "/" and i + 1 < n and line[i + 1] == "/":
            break
        else:
            out.append(ch)
        i += 1
    return "".join(out), in_string


@lru_cache(maxsize=65536)
def read_module(path: str) -> tuple[list[str], list[str]]:
    """(raw lines, masked lines)."""
    text = Path(path).read_bytes().decode("utf-8", "replace").lstrip(BOM)
    raw = re.split(r"\r\n|\n", text)
    masked, state = [], False
    for line in raw:
        m, state = mask_line(line, state)
        masked.append(m)
    return raw, masked


def procedures(path: str) -> list[Proc]:
    raw, masked = read_module(path)
    out, cur = [], None
    for i, line in enumerate(masked, 1):
        if cur is None:
            m = HEADER.match(line)
            if m:
                cur = Proc(m.group(2), i, i, bool(m.group(4)) or bool(re.search(r"\b(Экспорт|Export)\b", line, re.I)))
        elif FOOTER.match(line):
            cur.end = i
            out.append(cur)
            cur = None
    return out


def enclosing(procs: list[Proc], line: int) -> str:
    for p in procs:
        if p.start <= line <= p.end:
            return p.name
    return ""


def common_modules(root: Path) -> dict[str, str]:
    """name -> path of Ext/Module.bsl"""
    out = {}
    for p in (Path(root) / "CommonModules").glob("*/Ext/Module.bsl"):
        out[p.parent.parent.name] = str(p)
    return out


def all_modules(root: Path) -> list[Path]:
    return sorted(Path(root).rglob("*.bsl"))


@lru_cache(maxsize=4)
def ident_index(root: str) -> dict[str, list[str]]:
    """lower-case identifier -> files where it occurs (anywhere, including strings)."""
    rx = re.compile(IDENT)
    idx: dict[str, list[str]] = {}
    for f in all_modules(Path(root)):
        for tok in set(rx.findall(f.read_bytes().decode("utf-8", "replace").lower())):
            idx.setdefault(tok, []).append(str(f))
    return idx


def callers(root: Path, module: str, method: str) -> list[dict]:
    """[{file, procedure, line, form}] — one entry per call site."""
    root = Path(root)
    mod_rx = re.escape(module)
    met_rx = re.escape(method)
    qualified = re.compile(rf"(?<![\wА-Яа-яЁё.]){mod_rx}\s*\.\s*{met_rx}\s*\(", re.I)
    via_cm = re.compile(rf"{FACTORY}\s*\(\s*\"{mod_rx}\"\s*\)\s*\.\s*{met_rx}\s*\(", re.I)
    assign = re.compile(rf"(?<![\wА-Яа-яЁё.])({IDENT})\s*=\s*(?:{IDENT}\s*\.\s*)?{FACTORY}\s*\(\s*\"{mod_rx}\"\s*\)", re.I)
    own_path = str(root / "CommonModules" / module / "Ext" / "Module.bsl")
    unqualified = re.compile(rf"(?<![\wА-Яа-яЁё.]){met_rx}\s*\(", re.I)
    res = []
    idx = ident_index(str(root))
    files = set(idx.get(module.lower(), [])) & set(idx.get(method.lower(), []))
    if Path(own_path).exists():
        files.add(own_path)
    for fs in sorted(files):
        f = Path(fs)
        raw, masked = read_module(fs)
        procs = procedures(fs)
        # variables bound to the module: by procedure ('' = module level)
        bound: dict[str, set[str]] = {}
        for i, line in enumerate(raw, 1):
            code = masked[i - 1]
            low = code.lower()
            if "общиймодуль" not in low and "commonmodule" not in low:
                continue
            for m in assign.finditer(line.split("//")[0]):
                bound.setdefault(enclosing(procs, i), set()).add(m.group(1).lower())
        module_level = bound.get("", set())
        for i, line in enumerate(masked, 1):
            proc = enclosing(procs, i)
            hits = []
            if qualified.search(line):
                hits.append("qualified")
            if via_cm.search(raw[i - 1].split("//")[0]):
                hits.append("common-module")
            for var in bound.get(proc, set()) | module_level:
                if re.search(rf"(?<![\wА-Яа-яЁё.]){re.escape(var)}\s*\.\s*{met_rx}\s*\(", line, re.I):
                    hits.append("variable")
                    break
            if fs == own_path and unqualified.search(line) and not HEADER.match(line):
                hits.append("own-module")
            for h in hits[:1]:
                res.append({"file": f.relative_to(root).as_posix(), "procedure": proc, "line": i, "form": h})
    return res


def exported_methods(root: Path, server_only: bool = True) -> list[tuple[str, str]]:
    out = []
    for name, path in common_modules(root).items():
        if server_only and name.lower().endswith(("клиент", "client")):
            continue
        for p in procedures(path):
            if p.export:
                out.append((name, p.name))
    return out


@lru_cache(maxsize=4)
def _factory_modules(root: str) -> frozenset:
    names = set()
    for f in all_modules(Path(root)):
        text = f.read_bytes().decode("utf-8", "replace")
        if "модуль" in text.lower() or "commonmodule" in text.lower():
            names.update(m.group(1).lower() for m in FACTORY_CALL.finditer(text))
    return frozenset(names)


def factory_modules(root: Path) -> frozenset:
    """Lower-case names of common modules that appear in ОбщийМодуль("X") / CommonModule("X") anywhere in the code."""
    return _factory_modules(str(Path(root)))


def pick_methods(root: Path, count: int, seed: int, min_callers: int = 3, max_callers: int = 15,
                 need_form: str | None = None, sample: int = 400, min_namesakes: int = 1) -> list[dict]:
    """Random exported methods whose caller-procedure count is in range; optionally with at least one call of
    the given form ('variable' or 'common-module') and exported under the same name by at least min_namesakes
    common modules (a search by the bare name then finds the calls of the other modules too)."""
    rnd = random.Random(seed)
    names: dict[str, int] = {}
    for _, m in exported_methods(root, server_only=False):
        names[m.lower()] = names.get(m.lower(), 0) + 1
    cands = [x for x in exported_methods(root) if names[x[1].lower()] >= min_namesakes]
    rnd.shuffle(cands)
    # a call through a variable or the factory needs the module name in a factory call somewhere: skip the others
    # without computing their callers (the same methods are picked, they would fail the form check anyway)
    by_factory = factory_modules(root) if need_form in ("variable", "common-module") else None
    out = []
    for module, method in cands[:sample]:
        if by_factory is not None and module.lower() not in by_factory:
            continue
        cs = callers(root, module, method)
        procs = {(c["file"], c["procedure"]) for c in cs}
        if not (min_callers <= len(procs) <= max_callers):
            continue
        if need_form and not any(c["form"] == need_form for c in cs):
            continue
        out.append({"module": module, "method": method, "callers": len(procs), "namesakes": names[method.lower()]})
        if len(out) == count:
            break
    return out


def pick_definitions(root: Path, count: int, seed: int, min_namesakes: int = 2) -> list[dict]:
    """Exported methods of a server common module whose name is unique among exports but also names non-exported
    methods elsewhere, written in the task in lower case: a case-sensitive or first-hit search lands on the wrong one.
    Item: {name (lower case), file, procedure}."""
    root = Path(root)
    exports: dict[str, list[tuple[str, str]]] = {}
    others: dict[str, int] = {}
    for f in all_modules(root):
        rel = f.relative_to(root).as_posix()
        for p in procedures(str(f)):
            key = p.name.lower()
            if p.export and rel.startswith("CommonModules/"):
                exports.setdefault(key, []).append((rel, p.name))
            else:
                others[key] = others.get(key, 0) + 1
    cands = sorted((k, v[0]) for k, v in exports.items()
                   if len(v) == 1 and others.get(k, 0) >= min_namesakes - 1 and k != v[0][1] and len(k) >= 8)
    rnd = random.Random(seed)
    picked = rnd.sample(cands, min(count, len(cands)))
    return [{"name": k, "file": rel, "procedure": name} for k, (rel, name) in sorted(picked)]


def definition_truth(root: Path, file: str, procedure: str) -> list[dict]:
    return [{"file": file, "procedure": procedure}]
