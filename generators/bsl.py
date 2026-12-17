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
        # the module passed on as a parameter: a parameter named like a variable bound elsewhere in the file
        any_bound = set().union(*bound.values()) if bound else set()
        by_param: dict[str, set[str]] = {}
        for p in procs:
            head = " ".join(masked[p.start - 1:p.start + 9]).split(")")[0]
            names = {w.lower() for w in re.findall(IDENT, head.split("(", 1)[-1])} - {"знач", "val"}
            if names & any_bound:
                by_param[p.name] = names & any_bound
        for i, line in enumerate(masked, 1):
            proc = enclosing(procs, i)
            hits = []
            if qualified.search(line):
                hits.append("qualified")
            if via_cm.search(raw[i - 1].split("//")[0]):
                hits.append("common-module")
            for var in bound.get(proc, set()) | module_level | by_param.get(proc, set()):
                if re.search(rf"(?<![\wА-Яа-яЁё.]){re.escape(var)}\s*\.\s*{met_rx}\s*\(", line, re.I):
                    hits.append("variable")
                    break
            if fs == own_path and unqualified.search(line) and not HEADER.match(line):
                hits.append("own-module")
            for h in hits[:1]:
                res.append({"file": f.relative_to(root).as_posix(), "procedure": proc, "line": i, "form": h})
        # a call written over two lines (the line break stands at the dot): counted at the line of the method name
        text = "\n".join(masked)
        for m in re.finditer(rf"(?<![\wА-Яа-яЁё.])({IDENT})\s*\.\s*({met_rx})\s*\(", text, re.I):
            if "\n" not in text[m.start(1):m.start(2)]:
                continue
            i = text.count("\n", 0, m.start(2)) + 1
            proc, name = enclosing(procs, i), m.group(1).lower()
            form = ("qualified" if name == module.lower() else "variable"
                    if name in bound.get(proc, set()) | module_level | by_param.get(proc, set()) else "")
            if form:
                res.append({"file": f.relative_to(root).as_posix(), "procedure": proc, "line": i, "form": form, "split": True})
    return res


def _balanced(masked: list[str], line: int, col: int) -> str | None:
    """Text between the '(' at masked[line-1][col] and its matching ')', joined over lines; None if unbalanced."""
    depth, buf = 0, []
    for i in range(line - 1, min(len(masked), line + 200)):
        for ch in (masked[i][col:] if i == line - 1 else masked[i]):
            if ch == "(":
                depth += 1
                if depth == 1:
                    continue
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    return "".join(buf)
            buf.append(ch)
        buf.append(" ")
    return None


def _top_level_split(text: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts]


def signature(path: str, method: str) -> list[dict] | None:
    """Parameters of a procedure or function in a module: [{name, default}]; default is the text after '=' or None."""
    _, masked = read_module(path)
    for i, line in enumerate(masked, 1):
        m = HEADER.match(line)
        if m and m.group(2).lower() == method.lower():
            inner = _balanced(masked, i, line.index("(", m.start(2)))
            if inner is None:
                return None
            out = []
            for p in _top_level_split(inner):
                if p:
                    name, _, default = p.partition("=")
                    out.append({"name": re.sub(r"^(?:Знач|Val)\s+", "", name.strip(), flags=re.I).strip(),
                                "default": default.strip() or None})
            return out
    return None


def call_arguments(root: Path, module: str, method: str) -> list[dict]:
    """callers() plus the arguments of each call: args = argument texts, '' for an omitted one; None if unparsed."""
    root = Path(root)
    met_rx = re.compile(rf"(?:(?<=\.)|(?<![\wА-Яа-яЁё.])){re.escape(method)}\s*\(", re.I)
    out = []
    for c in callers(root, module, method):
        _, masked = read_module(str(root / c["file"]))
        m = met_rx.search(masked[c["line"] - 1])
        inner = _balanced(masked, c["line"], m.end() - 1) if m else None
        out.append({**c, "args": None if inner is None else ([] if not inner.strip() else _top_level_split(inner))})
    return out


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
    out = []
    for item in iter_methods(root, seed, min_callers, max_callers, need_form, sample, min_namesakes):
        out.append(item)
        if len(out) == count:
            break
    return out


def iter_methods(root: Path, seed: int, min_callers: int = 3, max_callers: int = 15, need_form: str | None = None,
                 sample: int = 400, min_namesakes: int = 1):
    """The candidates of pick_methods, lazily, in the same order."""
    rnd = random.Random(seed)
    names: dict[str, int] = {}
    for _, m in exported_methods(root, server_only=False):
        names[m.lower()] = names.get(m.lower(), 0) + 1
    cands = [x for x in exported_methods(root) if names[x[1].lower()] >= min_namesakes]
    rnd.shuffle(cands)
    # a call through a variable or the factory needs the module name in a factory call somewhere: skip the others
    # without computing their callers (the same methods are picked, they would fail the form check anyway)
    by_factory = factory_modules(root) if need_form in ("variable", "common-module") else None
    for module, method in cands[:sample]:
        if by_factory is not None and module.lower() not in by_factory:
            continue
        cs = callers(root, module, method)
        procs = {(c["file"], c["procedure"]) for c in cs}
        if not (min_callers <= len(procs) <= max_callers):
            continue
        if need_form and not any(c["form"] == need_form for c in cs):
            continue
        yield {"module": module, "method": method, "callers": len(procs), "namesakes": names[method.lower()]}


def name_calls(root: Path, method: str) -> int:
    """Lines with a call of any method of this name, whatever the module."""
    rx = re.compile(rf"(?<![\wА-Яа-яЁё]){re.escape(method)}\s*\(", re.I)
    return sum(bool(rx.search(line)) for f in ident_index(str(Path(root))).get(method.lower(), []) for line in read_module(f)[1])


def pick_signature_changes(root: Path, count: int, seed: int, param: str, need_form: str = "variable",
                           min_form: int = 1, min_callers: int = 3, max_callers: int = 15, sample: int = 6000,
                           min_namesakes: int = 1, min_noise: float = 0) -> list[dict]:
    """Exported methods to receive a new required last parameter: called in the given form at least min_form times,
    every call parsed, the signature parsed and free of the new name. min_noise: the bare name is called in at least
    that many times more places than the method itself (a text search drowns the right calls in namesakes)."""
    out = []
    for item in iter_methods(root, seed, min_callers, max_callers, need_form, sample, min_namesakes):
        path = str(Path(root) / "CommonModules" / item["module"] / "Ext" / "Module.bsl")
        sig = signature(path, item["method"])
        calls = call_arguments(root, item["module"], item["method"])
        if sig is None or any(p["name"].lower() == param.lower() for p in sig) or any(c["args"] is None for c in calls):
            continue
        if sum(c["form"] == need_form for c in calls) < min_form:
            continue
        text_calls = name_calls(root, item["method"])
        if text_calls < min_noise * len(calls):
            continue
        out.append({**item, "params": len(sig), "sites": len(calls), "text_calls": text_calls,
                    "forms": {f: sum(c["form"] == f for c in calls) for f in sorted({c["form"] for c in calls})}})
        if len(out) == count:
            break
    return out


def pick_signature_changes_main(root: Path, count: int, seed: int, param: str, main_forms: tuple = ("qualified",),
                                **kw) -> list[dict]:
    """pick_signature_changes plus one caller the task names as the place of the new logic: a call in one of
    main_forms (first in file order), so that the rest of the callers stay unnamed in the prompt."""
    out = []
    for item in pick_signature_changes(root, count * 4, seed, param, **kw):
        main = next((c for c in call_arguments(root, item["module"], item["method"]) if c["form"] in main_forms), None)
        if main is None:
            continue
        out.append({**item, "main_file": main["file"], "main_procedure": main["procedure"]})
        if len(out) == count:
            break
    return out


XML_HANDLER = re.compile(r"CommonModule\.([\wА-Яа-яЁё]+)\.([\wА-Яа-яЁё]+)")


@lru_cache(maxsize=4)
def _xml_handlers(root: str) -> frozenset:
    """(module, method) in lower case named as handlers in metadata XML: subscriptions, scheduled jobs and the like."""
    out = set()
    for d in ("EventSubscriptions", "ScheduledJobs", "IntegrationServices", "Bots", "CommonCommands"):
        for f in (Path(root) / d).rglob("*.xml"):
            for m in XML_HANDLER.finditer(f.read_bytes().decode("utf-8", "replace")):
                out.add((m.group(1).lower(), m.group(2).lower()))
    return frozenset(out)


def pick_cleanup_lists(root: Path, count: int, seed: int, unused: int = 2, min_callers: int = 2,
                       max_callers: int = 10) -> list[dict]:
    """A list of exported methods of one server common module "found unused" for deletion: `unused` of them are really
    unused (the name occurs nowhere but in its own header, not even in a string or a metadata handler), and one is
    called only through a CommonModule("X") variable from other modules. Item: {module, remove: [...], keep}."""
    root = Path(root)
    idx, handlers = ident_index(str(root)), _xml_handlers(str(root))
    word = lambda n: re.compile(rf"(?<![\wА-Яа-яЁё]){re.escape(n)}(?![\wА-Яа-яЁё])", re.I)
    by_factory = factory_modules(root)
    mods = sorted(common_modules(root).items())
    random.Random(seed).shuffle(mods)
    out = []
    for module, path in mods:
        if module.lower().endswith(("клиент", "client")) or module.lower() not in by_factory:
            continue
        exports = [p.name for p in procedures(path) if p.export]
        raw = "\n".join(read_module(path)[0])
        dead, kept = [], None
        for name in exports:
            if (module.lower(), name.lower()) in handlers:
                continue
            files = idx.get(name.lower(), [])
            if files == [path] and len(word(name).findall(raw)) == 1:
                dead.append(name)
            elif kept is None and len(word(name).findall(raw)) == 1:
                cs = callers(root, module, name)
                procs = {(c["file"], c["procedure"]) for c in cs}
                if cs and all(c["form"] == "variable" for c in cs) and min_callers <= len(procs) <= max_callers:
                    kept = {"name": name, "callers": len(procs)}
        if len(dead) >= unused and kept:
            rnd = random.Random(f"{seed}:{module}")
            remove = rnd.sample(dead, unused)
            listed = remove + [kept["name"]]
            rnd.shuffle(listed)
            out.append({"module": module, "listed": listed, "listed_text": ", ".join(f"«{n}»" for n in listed),
                        "remove": sorted(remove), "keep": kept["name"],
                        "keep_callers": kept["callers"]})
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


# --- a method named in a string: "Module.Method" handed to a background run, call text for Execute/Eval ------------

def string_refs(root: Path, module: str, method: str, bare: bool = True) -> list[dict]:
    """Places that name the method inside a string literal: [{file, procedure, line, form: "string"}]. The platform
    runs such a method by its name, so a search for calls (and a call graph) does not see the place."""
    root = Path(root)
    rx = re.compile(rf"(?<![\wА-Яа-яЁё.]){re.escape(module)}\.{re.escape(method)}(?![\wА-Яа-яЁё])", re.I)
    # inside its own module the method is also named bare: Methods.Insert("Method") registers it for a call as
    # arbitrary code (SSL), and a rename has to change that string too
    bare_rx = re.compile(rf"\"{re.escape(method)}\"", re.I)
    own_path = Path(root) / "CommonModules" / module / "Ext" / "Module.bsl"
    own = own_path.as_posix().lower()
    idx = ident_index(str(root))
    files = {Path(f).as_posix().lower(): f for f in set(idx.get(module.lower(), [])) & set(idx.get(method.lower(), []))}
    if bare and own_path.exists():
        files.setdefault(own, str(own_path))
    res = []
    for key, fs in sorted(files.items()):
        raw, masked = read_module(fs)
        procs = None
        is_own = key == own
        for i, line in enumerate(raw, 1):
            code = masked[i - 1]
            # inside a literal the masked line holds a space where the raw line holds the name
            hits = [m.start() for m in rx.finditer(line)] + ([m.start() + 1 for m in bare_rx.finditer(line)] if bare and is_own else [])
            if any(p < len(code) and code[p] == " " for p in hits):
                procs = procs if procs is not None else procedures(fs)
                res.append({"file": Path(fs).relative_to(root).as_posix(), "procedure": enclosing(procs, i), "line": i,
                            "form": "string"})
    return res


def callers_with_strings(root: Path, module: str, method: str) -> list[dict]:
    """Call sites plus the places that name the method in a string."""
    return callers(root, module, method) + string_refs(root, module, method)


STRING_NAME = re.compile(r"\"([A-Za-zА-Яа-яЁё_]\w*)\.([A-Za-zА-Яа-яЁё_]\w*)\"")


def pick_string_named(root: Path, count: int, seed: int, max_callers: int = 15, min_string: int = 1) -> list[dict]:
    """Exported methods of common modules that some code names in a string literal ("Module.Method"), at least
    min_string such places inside procedures and at most max_callers calling procedures in all.
    Item: {module, method, callers, string, called} - `called` is the number of ordinary call sites."""
    root = Path(root)
    exported = {(m.lower(), p.lower()): (m, p) for m, p in exported_methods(root, server_only=False)}
    cands = set()
    for f in all_modules(root):
        for m in STRING_NAME.finditer(f.read_bytes().decode("utf-8", "replace")):
            key = (m.group(1).lower(), m.group(2).lower())
            if key in exported:
                cands.add(exported[key])
    cands = sorted(cands)
    random.Random(seed).shuffle(cands)
    out = []
    for module, method in cands:
        # the pick keeps the rule it was frozen with (qualified strings only); the reference names bare ones too
        strings = [s for s in string_refs(root, module, method, bare=False) if s["procedure"]]
        if len({(s["file"], s["procedure"]) for s in strings}) < min_string:
            continue
        calls = callers(root, module, method)
        procs = {(c["file"], c["procedure"]) for c in calls + strings}
        if len(procs) > max_callers or any(not c["procedure"] for c in calls):
            continue
        out.append({"module": module, "method": method, "callers": len(procs), "string": len(strings),
                    "called": len(calls)})
        if len(out) == count:
            break
    return out
