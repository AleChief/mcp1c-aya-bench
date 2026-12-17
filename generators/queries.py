"""Block 3: queries written as one string literal inside a server procedure.

The same extractor reads the query back from the module the agent edited, so a task only uses procedures where the
query text is a single literal assigned to `<Запрос>.Текст` or passed to `Новый Запрос("…")`. Batches with temporary
tables are skipped: the result of the last statement would hide changes elsewhere.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

from . import bsl

ASSIGN = re.compile(r"(?:\.\s*(?:Текст|Text)\s*=\s*|Новый\s+Запрос\s*\(\s*|New\s+Query\s*\(\s*)\"", re.I)
SERVER_MODULES = ("ManagerModule.bsl", "ObjectModule.bsl", "Module.bsl")


def _literal_at(lines: list[str], line_idx: int, col: int) -> tuple[str, int] | None:
    """Parse a BSL string literal starting at lines[line_idx][col] == '"'. Returns (text, end line index)."""
    out, i, j = [], line_idx, col + 1
    while i < len(lines):
        s = lines[i]
        while j < len(s):
            ch = s[j]
            if ch == '"':
                if j + 1 < len(s) and s[j + 1] == '"':
                    out.append('"')
                    j += 2
                    continue
                return "".join(out), i
            out.append(ch)
            j += 1
        i += 1
        if i >= len(lines):
            return None
        stripped = lines[i].lstrip()
        if not stripped.startswith("|"):
            return None
        out.append("\n")
        j = len(lines[i]) - len(stripped) + 1
    return None


def query_literals(path: str, proc: bsl.Proc) -> list[tuple[int, str]]:
    raw, masked = bsl.read_module(path)
    res = []
    for k in range(proc.start - 1, proc.end):
        m = ASSIGN.search(masked[k])
        if not m:
            continue
        lit = _literal_at(raw, k, m.end() - 1)
        if lit is None:
            continue
        text = lit[0]
        if re.match(r"\s*(ВЫБРАТЬ|SELECT)\b", text, re.I):
            res.append((k + 1, text))
    return res


def extract(path: str, procedure: str) -> str | None:
    """The single query literal of a procedure, or None if there is not exactly one."""
    for p in bsl.procedures(path):
        if p.name.lower() == procedure.lower():
            lits = query_literals(path, p)
            return lits[0][1] if len(lits) == 1 else None
    return None


def simple(text: str) -> bool:
    t = text.upper()
    if ";" in text.strip().rstrip(";"):
        return False  # batch
    if re.search(r"\b(ПОМЕСТИТЬ|INTO|ОБЪЕДИНИТЬ|UNION|ИТОГИ|TOTALS|ДЛЯ\s+ИЗМЕНЕНИЯ|FOR\s+UPDATE)\b", t):
        return False
    if re.search(r"&\w*\s*\)?\s*$", t) is None and "&" in t and re.search(r"\{|\}", text):
        return False
    return "{" not in text  # no DCS-style braces, no StrReplace placeholders like %Поле%
                            # (checked below)


def candidates(root: Path, max_lines: int = 40) -> list[dict]:
    """[{file, procedure, line, text}] — server procedures with exactly one simple query literal."""
    root = Path(root)
    out = []
    for f in bsl.all_modules(root):
        if f.name not in SERVER_MODULES or "Forms" in f.parts or f.parent.parent.name.lower().endswith(("клиент", "client")):
            continue
        fs = str(f)
        upper = f.read_bytes().decode("utf-8", "replace").upper()
        if "ВЫБРАТЬ" not in upper and "SELECT" not in upper:  # a configuration in English writes its queries in English
            continue
        for p in bsl.procedures(fs):
            lits = query_literals(fs, p)
            if len(lits) != 1:
                continue
            line, text = lits[0]
            if not simple(text) or "%" in text or text.count("\n") + 1 > max_lines:
                continue
            out.append({"file": f.relative_to(root).as_posix(), "procedure": p.name, "line": line, "text": text})
    return out


def pick(root: Path, count: int, seed: int, **kw) -> list[dict]:
    c = candidates(root, **kw)
    rnd = random.Random(seed)
    return rnd.sample(c, min(count, len(c)))


# --- task instances that need the infobase ------------------------------------------------------

PRIMITIVE = ("xs:string", "xs:decimal", "xs:dateTime", "xs:boolean")
REF_KINDS = ("Справочник.", "Документ.", "ПланВидовХарактеристик.", "ПланСчетов.")


def _module_title(file: str) -> str:
    """'Documents/X/Ext/ManagerModule.bsl' -> 'модуль менеджера Documents.X'; common module -> 'общий модуль X'."""
    parts = file.split("/")
    if parts[0] == "CommonModules":
        return f"общий модуль «{parts[1]}»"
    kind = {"ManagerModule.bsl": "модуль менеджера", "ObjectModule.bsl": "модуль объекта"}.get(parts[-1], "модуль")
    owner = {"Catalogs": "справочника", "Documents": "документа", "InformationRegisters": "регистра сведений",
             "AccumulationRegisters": "регистра накопления", "AccountingRegisters": "регистра бухгалтерии",
             "DataProcessors": "обработки", "Reports": "отчёта", "ChartsOfCharacteristicTypes": "плана видов характеристик",
             "ChartsOfAccounts": "плана счетов", "BusinessProcesses": "бизнес-процесса", "Tasks": "задачи",
             "ExchangePlans": "плана обмена", "Enums": "перечисления", "DocumentJournals": "журнала документов",
             "CalculationRegisters": "регистра расчёта", "ChartsOfCalculationTypes": "плана видов расчёта"}.get(parts[0], parts[0])
    return f"{kind} {owner} «{parts[1]}»"


def _ru_names(d: dict) -> dict:
    """Source tables and column types in the Russian form the generator matches (an English-script infobase reports
    'Catalog.X'); the queries it builds run in either language."""
    from . import metadata

    if d.get("ok"):
        d["sources"] = [metadata.ru_full_name(x) for x in d.get("sources", [])]
        d["types"] = {k: [metadata.ru_full_name(t) for t in v] for k, v in (d.get("types") or {}).items()}
    return d


def _norm(s: str) -> str:
    return re.sub(r"[\s_]", "", s).lower()


MAX_SYNONYM = 60  # longer synonyms are notes (law references and the like), not what a user calls a field
MIN_ROWS = 3  # fewer rows make a wrong query pass by chance too easily


def _base_ok(ib, text: str, max_rows: int, min_rows: int = MIN_ROWS) -> dict | None:
    r = ib.query(text, max_rows)
    if not r.get("ok") or not (min_rows <= r["count"] <= max_rows):
        return None
    return r


def _unique_source(c: dict, cands: list[dict], sources: list[str], root: Path) -> tuple[str, str] | None:
    """The single source table of the query, if no other candidate query of the same module reads it."""
    from . import metadata

    if len(sources) != 1:
        return None
    table = sources[0]
    obj = ".".join(table.split(".")[:2])
    if any(o["file"] == c["file"] and o["procedure"] != c["procedure"] and obj.lower() in o["text"].lower() for o in cands):
        return None
    syn = metadata.object_synonym(root, table)
    return (table, syn) if syn else None


def _unique_synonyms(attrs: list[dict]) -> list[dict]:
    """Attributes whose synonym names exactly one attribute of the object: otherwise the task is ambiguous."""
    seen = {}
    for a in attrs:
        seen[_norm(a["synonym"])] = seen.get(_norm(a["synonym"]), 0) + 1
    return [a for a in attrs if seen[_norm(a["synonym"])] == 1]


def _hops(root: Path, obj: str, depth: int, leaf) -> list[tuple[list[dict], dict]]:
    """Attribute chains from a ref object: depth 1 -> [([], leaf)], depth 2 -> [([ref attr], leaf of its object)].
    Every hop and the leaf are named by a synonym unique within their object; deprecated attributes are skipped."""
    from . import metadata

    attrs = [a for a in _unique_synonyms(metadata.attributes(root, obj))
             if a["synonym"] and len(a["synonym"]) <= MAX_SYNONYM and not metadata.deprecated(a)]
    if depth == 1:
        return [([], a) for a in attrs if leaf(a)]
    out = []
    for a in attrs:
        nxt = metadata.ref_object(a["types"][0]) if len(a["types"]) == 1 else ""
        if nxt and nxt != obj:
            out += [([a] + chain, b) for chain, b in _hops(root, nxt, depth - 1, leaf)]
    return out


def pick_add_field(root: Path, count: int, seed: int, config_id: str, max_rows: int = 2000, scan: int = 400,
                   locate: str = "by_name", exclude: set | None = None, depth: int = 1, allow_reuse: bool = False) -> list[dict]:
    """A ref column of a working query + a primitive header attribute of the referenced object, named in the task by
    its synonym. Reference = the original query plus that field, built by QuerySchema in the infobase.
    locate='by_source': the task names the module and the table the query reads (by synonym), not the procedure."""
    from bench.infobase import Infobase
    from . import metadata

    rnd = random.Random(seed)
    cands = candidates(root)
    rnd.shuffle(cands)
    out = []
    taken: set = set()  # (object, attribute chain) already used: one instance per chain
    exclude = set() if allow_reuse else (exclude or set())
    with Infobase(config_id) as ib:
        for c in cands[:scan]:
            if (c["file"], c["procedure"]) in exclude or any(w in c["text"].lower() for w in ("удалить", "delete")):
                continue  # "Удалить…" objects are kept for old data only
            base = _base_ok(ib, c["text"], max_rows)
            if base is None:
                continue
            d = _ru_names(ib.call("describe", text=c["text"]))
            if not d.get("ok") or len(d["fields"]) != len(d["aliases"]):
                continue
            source = None
            if locate == "by_source":
                source = _unique_source(c, cands, d["sources"], root)
                if source is None:
                    continue
            options = []
            for expr, alias in zip(d["fields"], d["aliases"]):
                types = d["types"].get(alias, [])
                if len(types) != 1 or not types[0].startswith(REF_KINDS):
                    continue
                leaf = (lambda a: len(a["types"]) == 1 and a["types"][0] in PRIMITIVE and _norm(a["synonym"]) != _norm(a["name"])
                        and a["name"].lower() not in c["text"].lower())
                options += [(expr, alias, types[0], chain, a) for chain, a in _hops(root, types[0], depth, leaf)]
            rnd.shuffle(options)
            for expr, alias, obj, chain, a in options[:3]:
                path = "".join(f".{h['name']}" for h in chain) + f".{a['name']}"
                if (obj, path) in taken:
                    continue
                new_alias = (f"{alias}{a['name']}" if not chain else "".join(h["name"] for h in chain) + a["name"])[:60]
                ref = ib.call("schema_add_field", text=c["text"], expr=f"{expr}{path}", alias=new_alias)
                if not ref.get("ok"):
                    continue
                res = _base_ok(ib, ref["text"], max_rows)
                if res is None:
                    continue
                col = [x.lower() for x in res["columns"]].index(new_alias.lower())
                if not any(r[col] not in (None, "", 0, False, "0001-01-01T00:00:00") for r in res["rows"]):
                    continue  # the new column must carry data, or any answer would pass
                taken.add((obj, path))
                out.append({**c, "module_title": _module_title(c["file"]), "column": alias, "object": obj,
                            "attribute": a["name"], "synonym": a["synonym"], "alias": new_alias,
                            "via": " → ".join(f"«{h['synonym']}»" for h in chain), "path": path,
                            "source": source[0] if source else "", "source_synonym": source[1] if source else "",
                            "reference": _ref(ref["text"], res)})
                break
            if len(out) == count:
                break
    return out


def pick_add_filter(root: Path, count: int, seed: int, config_id: str, max_rows: int = 2000, scan: int = 400,
                    exclude: set | None = None, depth: int = 1, allow_reuse: bool = False) -> list[dict]:
    """Keep only rows whose ref column has a boolean attribute set; the filter must remove some rows but not all."""
    from bench.infobase import Infobase
    from . import metadata

    rnd = random.Random(seed)
    cands = candidates(root)
    rnd.shuffle(cands)
    out = []
    taken: set = set()  # (object, attribute chain) already used: one instance per chain
    exclude = set() if allow_reuse else (exclude or set())
    with Infobase(config_id) as ib:
        for c in cands[:scan]:
            if (c["file"], c["procedure"]) in exclude or any(w in c["text"].lower() for w in ("удалить", "delete")):
                continue  # "Удалить…" objects are kept for old data only
            base = _base_ok(ib, c["text"], max_rows)
            if base is None:
                continue
            d = _ru_names(ib.call("describe", text=c["text"]))
            if not d.get("ok") or len(d["fields"]) != len(d["aliases"]):
                continue
            options = []
            for expr, alias in zip(d["fields"], d["aliases"]):
                types = d["types"].get(alias, [])
                if len(types) == 1 and types[0].startswith(REF_KINDS):
                    options += [(expr, alias, types[0], chain, a)
                                for chain, a in _hops(root, types[0], depth, lambda a: a["types"] == ["xs:boolean"])]
            rnd.shuffle(options)
            for expr, alias, obj, chain, a in options[:4]:
                path = "".join(f".{h['name']}" for h in chain) + f".{a['name']}"
                if (obj, path) in taken:
                    continue
                for value, word in ((True, "установлен"), (False, "не установлен")):
                    cond = f"{expr}{path} = {'ИСТИНА' if value else 'ЛОЖЬ'}"
                    ref = ib.call("schema_add_condition", text=c["text"], cond=cond)
                    if not ref.get("ok"):
                        continue
                    res = _base_ok(ib, ref["text"], max_rows, min_rows=1)
                    if res is None or res["count"] >= base["count"]:
                        continue
                    taken.add((obj, path))
                    out.append({**c, "module_title": _module_title(c["file"]), "column": alias, "object": obj,
                                "attribute": a["name"], "synonym": a["synonym"], "flag": word, "condition": cond,
                                "via": " → ".join(f"«{h['synonym']}»" for h in chain),
                                "reference": _ref(ref["text"], res)})
                    break
                else:
                    continue
                break
            if len(out) == count:
                break
    return out


def pick_join_register(root: Path, count: int, seed: int, config_id: str, max_rows: int = 2000, scan: int = 600,
                       exclude: set | None = None, allow_reuse: bool = False, flag: bool = False) -> list[dict]:
    """Add a resource of an information register whose only dimension has the type of a ref column: a left join
    (the slice of last values for a periodic register); rows must not be lost or multiplied.
    flag=True: the value is taken only from register records with a boolean resource set (non-periodic registers):
    the condition belongs to the join; put into WHERE it drops rows, and the data must show that."""
    from bench.infobase import Infobase
    from . import metadata

    by_type: dict[str, list[dict]] = {}
    for r in metadata.info_registers(str(root)):
        if len(r["dimensions"]) == 1 and len(r["dimensions"][0]["types"]) == 1 and r["synonym"]:
            obj = metadata.ref_object(r["dimensions"][0]["types"][0])
            if obj:
                by_type.setdefault(obj, []).append(r)
    rnd = random.Random(seed)
    cands = candidates(root)
    rnd.shuffle(cands)
    out = []
    exclude = set() if allow_reuse else (exclude or set())
    used_regs: set = set()  # one instance per register
    with Infobase(config_id) as ib:
        for c in cands[:scan]:
            if (c["file"], c["procedure"]) in exclude or any(w in c["text"].lower() for w in ("удалить", "delete")):
                continue  # "Удалить…" objects are kept for old data only
            base = _base_ok(ib, c["text"], max_rows)
            if base is None:
                continue
            d = _ru_names(ib.call("describe", text=c["text"]))
            if not d.get("ok") or len(d["fields"]) != len(d["aliases"]):
                continue
            options = []
            for expr, alias in zip(d["fields"], d["aliases"]):
                types = d["types"].get(alias, [])
                if len(types) != 1 or "." not in expr:
                    continue
                for r in by_type.get(types[0], []):
                    if r["name"].lower() in c["text"].lower():
                        continue
                    for res in _unique_synonyms(r["resources"]):
                        if len(res["types"]) == 1 and res["types"][0] in PRIMITIVE and res["synonym"] \
                                and not metadata.deprecated(res):
                            options.append((expr, alias, r, res))
            rnd.shuffle(options)
            if flag:
                options = [(expr, alias, r, res, f) for expr, alias, r, res in options if not r["periodic"]
                           for f in _unique_synonyms(r["resources"])
                           if f["types"] == ["xs:boolean"] and f["name"] != res["name"] and f["synonym"]]
            else:
                options = [o + (None,) for o in options]
            for expr, alias, r, res, f in [o for o in options if o[2]["name"] not in used_regs][:40 if flag else 4]:
                table = f"РегистрСведений.{r['name']}" + (".СрезПоследних" if r["periodic"] else "")
                dim = r["dimensions"][0]["name"]
                new_alias = f"{r['name']}{res['name']}"[:60]
                cond = f"ДопРегистр.{dim} = {expr}" + (f" И ДопРегистр.{f['name']} = ИСТИНА" if f else "")
                ref = ib.call("schema_add_join", text=c["text"], table=table, alias="ДопРегистр",
                              cond=cond, field=f"ДопРегистр.{res['name']}", field_alias=new_alias)
                if not ref.get("ok"):
                    continue
                got = _base_ok(ib, ref["text"], max_rows)
                if got is None or got["count"] != base["count"]:
                    continue
                col = [x.lower() for x in got["columns"]].index(new_alias.lower())
                filled = sum(1 for row in got["rows"] if row[col] not in (None, "", 0, False, "0001-01-01T00:00:00"))
                if not 0 < filled:
                    continue
                if f:  # the trap must be visible in the data: the same condition in WHERE loses rows
                    plain = ib.call("schema_add_join", text=c["text"], table=table, alias="ДопРегистр",
                                    cond=f"ДопРегистр.{dim} = {expr}", field=f"ДопРегистр.{res['name']}", field_alias=new_alias)
                    wrong = plain.get("ok") and ib.call("schema_add_condition", text=plain["text"], cond=f"ДопРегистр.{f['name']} = ИСТИНА")
                    got_wrong = wrong and wrong.get("ok") and ib.query(wrong["text"], max_rows)
                    if not got_wrong or not got_wrong.get("ok") or got_wrong["count"] >= base["count"]:
                        continue
                used_regs.add(r["name"])
                out.append({**c, "module_title": _module_title(c["file"]), "column": alias, "register": r["name"],
                            "register_synonym": r["synonym"], "periodic": r["periodic"], "resource": res["name"],
                            "synonym": res["synonym"], "alias": new_alias,
                            "slice": "последнее (актуальное) значение " if r["periodic"] else "значение ",
                            "flag": f["name"] if f else "", "flag_synonym": f["synonym"] if f else "",
                            "reference": _ref(ref["text"], got)})
                break
            if len(out) == count:
                break
    return out


def _ref(text: str, res: dict) -> dict:
    return {"text": text, "columns": res["columns"], "rows": res["rows"], "count": res["count"]}
