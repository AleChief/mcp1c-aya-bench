"""The agent's answer checked against the dump: are the places it names real?

The checker scores an answer against the reference: an item outside it lowers precision, whatever it is. This module
splits those extra items by what the dump says about them:

  real          the place exists (a namesake's caller, a subscription to another event): a wrong pick
  typo          the file exists and has a procedure whose name differs by a letter or two: a misspelt real name
  elsewhere     the procedure exists, but in another module: the right name put in the wrong file, or the called
                method named instead of the calling one
  no-procedure  the file exists, and no procedure of that name or near it exists anywhere in the dump
  no-file       the module or object is not in the dump at all

The last four are not real places. Items that match the reference are real by construction and are only counted.
Works on set-type answers (callers, definitions, subscriptions, members); other checks have no list to verify.
"""

from __future__ import annotations

import difflib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from .check import _key, last_json, norm_path

KIND_DIR = {"document": "Documents", "catalog": "Catalogs", "informationregister": "InformationRegisters",
            "accumulationregister": "AccumulationRegisters", "accountingregister": "AccountingRegisters",
            "chartofcharacteristictypes": "ChartsOfCharacteristicTypes", "chartofaccounts": "ChartsOfAccounts",
            "dataprocessor": "DataProcessors", "report": "Reports", "exchangeplan": "ExchangePlans",
            "businessprocess": "BusinessProcesses", "task": "Tasks", "enum": "Enums"}


@lru_cache(maxsize=4)
def dump_files(root: str) -> dict[str, str]:
    """Lower-case relative path -> real path, for every file of a dump (paths in answers come in any case)."""
    out = {}
    base = len(root.rstrip("\\/")) + 1
    for d, _, files in os.walk(root):
        for f in files:
            full = os.path.join(d, f)
            out[full[base:].replace("\\", "/").lower()] = full
    return out


@lru_cache(maxsize=4096)
def _procedures(path: str) -> frozenset:
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    return frozenset(m.lower() for m in re.findall(
        r"^[ \t]*(?:Procedure|Function|Процедура|Функция)[ \t]+([\w]+)[ \t]*\(", text, re.M | re.I))


@lru_cache(maxsize=4)
def _all_procedures(root: str) -> frozenset:
    """Every procedure name of the dump; built once, and only when an answer names one its file does not have."""
    return frozenset(n for k, f in dump_files(root).items() if k.endswith(".bsl") for n in _procedures(f))


def _place(item, root: str) -> str:
    files = dump_files(root)
    if not isinstance(item, dict):
        return "no-file"
    path = files.get(norm_path(str(item.get("file", ""))))
    if path is None:
        return "no-file"
    proc = str(item.get("procedure", "")).strip().lower()
    here = _procedures(path)
    if proc in here:
        return "real"
    if difflib.get_close_matches(proc, here, n=1, cutoff=0.9):
        return "typo"
    return "elsewhere" if proc in _all_procedures(root) else "no-procedure"


def _subscription(item, root: str) -> str:
    name = item.get("name", "") if isinstance(item, dict) else str(item)
    return "real" if f"eventsubscriptions/{name.strip().lower()}.xml" in dump_files(root) else "no-file"


@lru_cache(maxsize=256)
def _member_names(path: str) -> frozenset:
    return frozenset(n.lower() for n in re.findall(r"<Name>([^<]+)</Name>", Path(path).read_text(
        encoding="utf-8-sig", errors="replace")))


def _member(item, inst: dict, root: str) -> str:
    it = inst.get("item") or {}
    path = dump_files(root).get(f"{KIND_DIR.get(str(it.get('kind', '')).lower(), '?').lower()}/"
                                f"{str(it.get('name', '')).lower()}.xml")
    if path is None:
        return "no-file"
    return "real" if str(item).strip().lower() in _member_names(path) else "no-procedure"


def verify(inst: dict, answer: str, root: str) -> dict | None:
    """Counts per class for one answer; None when the task has no list answer."""
    spec = inst["check"]
    if spec["type"] != "set":
        return None
    obj = last_json(answer)
    got = (obj or {}).get(spec["field"]) if isinstance(obj, dict) else None
    if not isinstance(got, list):
        return {"parsed": False}
    key, truth_key = spec.get("key"), spec.get("truth_key", spec.get("key"))
    truth = {_key(x, truth_key, spec.get("normalize")) for x in inst["truth"]}
    out = {"parsed": True, "truth": 0, "real": 0, "typo": 0, "elsewhere": 0, "no-procedure": 0, "no-file": 0,
           "made_up": []}
    for item in got:
        if _key(item, key, spec.get("normalize")) in truth:
            out["truth"] += 1
            continue
        if spec["field"] in ("callers", "definitions"):
            cls = _place(item, root)
        elif spec["field"] == "subscriptions":
            cls = _subscription(item, root)
        else:
            cls = _member(item, inst, root)
        out[cls] += 1
        if cls != "real":
            out["made_up"].append({"class": cls, "item": item})
    out["made_up"] = out["made_up"][:20]
    return out


def verify_suite(results: Path, instances: dict[str, dict], root: str) -> list[dict]:
    """Every scored session of a results tree: <results>/<model>/<slot>/<instance>/run*/{score,meta}.json."""
    rows = []
    for sc in sorted(results.glob("*/*/*/run*/score.json")):
        s = json.loads(sc.read_text(encoding="utf-8"))
        inst = instances.get(s.get("instance"))
        meta = sc.parent / "meta.json"
        if inst is None or not meta.exists():
            continue
        v = verify(inst, json.loads(meta.read_text(encoding="utf-8")).get("answer") or "", root)
        if v is None:
            continue
        model, slot = sc.parts[-5], sc.parts[-4]
        rows.append({"model": model, "slot": slot, "instance": s["instance"], "run": sc.parent.name,
                     "passed": s.get("passed"), **v})
    return rows


def table(rows: list[dict]) -> str:
    """Per model and slot: answers, items named, how many outside the reference are real and how many made up."""
    groups: dict[tuple, dict] = {}
    for r in rows:
        g = groups.setdefault((r["model"], r["slot"]), {"n": 0, "unparsed": 0, "truth": 0, "real": 0, "typo": 0,
                                                         "elsewhere": 0, "made": 0, "with_made": 0})
        g["n"] += 1
        if not r["parsed"]:
            g["unparsed"] += 1
            continue
        made = r["no-procedure"] + r["no-file"]
        for k in ("truth", "real", "typo", "elsewhere"):
            g[k] += r[k]
        g["made"] += made
        g["with_made"] += bool(made + r["typo"] + r["elsewhere"])
    out = ["| Модель | Вариант | Ответов | Без JSON | Из эталона | Лишние настоящие | Опечатка | Не тот модуль | "
           "Нет такого | Ответов с ненастоящим местом |", "|---|---|---|---|---|---|---|---|---|---|"]
    for (m, s), g in sorted(groups.items()):
        out.append(f"| {m} | {s} | {g['n']} | {g['unparsed']} | {g['truth']} | {g['real']} | {g['typo']} | "
                   f"{g['elsewhere']} | {g['made']} | {g['with_made']} |")
    out.append("\nЛишние настоящие - место есть в выгрузке, но не в эталоне (тёзка, другое событие). Опечатка - в модуле "
               "есть процедура с почти тем же именем. Не тот модуль - процедура есть, но в другом файле. Нет такого - "
               "ни файла, ни процедуры, ни похожего имени.")
    return "\n".join(out)
