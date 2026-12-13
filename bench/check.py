"""Deterministic answer checks: the agent ends its answer with a JSON block; the check compares it with the truth."""

from __future__ import annotations

import json
import re

MD_KINDS = {
    "регистрнакопления": "accumulationregister", "регистрсведений": "informationregister",
    "регистрбухгалтерии": "accountingregister", "регистррасчета": "calculationregister",
    "справочник": "catalog", "документ": "document", "перечисление": "enum", "общиймодуль": "commonmodule",
    "регистрынакопления": "accumulationregister", "регистрысведений": "informationregister",
    "регистрыбухгалтерии": "accountingregister", "справочники": "catalog", "документы": "document",
    "catalogs": "catalog", "documents": "document", "accumulationregisters": "accumulationregister",
    "informationregisters": "informationregister", "accountingregisters": "accountingregister",
}


def last_json(answer: str) -> dict | None:
    """The last ```json fenced block, or else the last {...} that parses."""
    blocks = re.findall(r"```(?:json)?\s*\n(.*?)```", answer, re.S)
    for b in reversed(blocks):
        try:
            return json.loads(b)
        except ValueError:
            continue
    for m in reversed(list(re.finditer(r"\{.*\}", answer, re.S))):
        try:
            return json.loads(m.group(0))
        except ValueError:
            continue
    return None


def norm_md_ref(s: str) -> str:
    s = s.strip().replace(" ", "")
    if "." in s:
        kind, rest = s.split(".", 1)
        return f"{MD_KINDS.get(kind.lower(), kind.lower())}.{rest.lower()}"
    return s.lower()


def norm_path(s: str) -> str:
    """Lower-case path relative to the dump root; an EDT project path is mapped to the Designer XML layout
    (src/Documents/D/Forms/F/Module.bsl -> documents/d/forms/f/ext/form/module.bsl)."""
    p = s.strip().replace("\\", "/").lstrip("./").lower()
    if p.startswith("src/"):
        p = p[4:]
    parts = p.split("/")
    if p.endswith(".bsl") and "ext" not in parts[:-1] and len(parts) >= 3:
        form = parts[-1] == "module.bsl" and parts[-3] in ("forms", "commonforms")
        parts[-1:] = ["ext", "form", "module.bsl"] if form else ["ext", parts[-1]]
        p = "/".join(parts)
    return p


def _key(x, key, normalize: str | None):
    if key is None:
        v = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, sort_keys=True)
        return norm_md_ref(v) if normalize == "md-ref" else v.strip().lower()
    keys = key if isinstance(key, list) else [key]
    parts = []
    for k in keys:
        v = str((x or {}).get(k, "")) if isinstance(x, dict) else ""
        parts.append(norm_path(v) if k == "file" else v.strip().lower())
    return "|".join(parts)


def check_set(answer_obj: dict | None, truth: list, spec: dict) -> dict:
    field, key = spec.get("field"), spec.get("key")
    truth_key = spec.get("truth_key", key)
    got_list = (answer_obj or {}).get(field) if isinstance(answer_obj, dict) else None
    if not isinstance(got_list, list):
        return {"passed": False, "parsed": False, "recall": 0.0, "precision": 0.0, "missing": [], "extra": []}
    got = {_key(x, key, spec.get("normalize")) for x in got_list}
    exp = {_key(x, truth_key, spec.get("normalize")) for x in truth}
    tp = len(got & exp)
    recall = tp / len(exp) if exp else (1.0 if not got else 0.0)
    precision = tp / len(got) if got else (1.0 if not exp else 0.0)
    need = spec.get("pass", {})
    passed = recall >= need.get("recall", 1.0) and precision >= need.get("precision", 1.0)
    return {"passed": passed, "parsed": True, "recall": round(recall, 3), "precision": round(precision, 3),
            "missing": sorted(exp - got)[:50], "extra": sorted(got - exp)[:50], "n_truth": len(exp), "n_got": len(got)}


def xml_to_edt(rel: str) -> str:
    """Path of a module in a Configurator XML dump -> the same module in a 1C:EDT project:
    CommonModules/X/Ext/Module.bsl -> src/CommonModules/X/Module.bsl,
    Documents/X/Forms/F/Ext/Form/Module.bsl -> src/Documents/X/Forms/F/Module.bsl."""
    parts = [p for p in rel.replace("\\", "/").split("/") if p != "Ext"]
    if len(parts) >= 2 and parts[-2] == "Form" and parts[-1] == "Module.bsl":
        del parts[-2]
    return "/".join(["src", *parts])


def check_query_result(instance: dict, ws, ib) -> dict:
    """Block 3: read the query back from the edited module, run it, compare with the reference result."""
    from pathlib import Path

    from generators import queries

    from .infobase import compare

    item = instance["item"]
    path = Path(ws) / item["file"]
    if not path.exists() and (Path(ws) / "src").is_dir():
        path = Path(ws) / xml_to_edt(item["file"])
    if not path.exists():
        return {"passed": False, "reason": "module missing"}
    queries.bsl.read_module.cache_clear()
    text = queries.extract(str(path), item["procedure"])
    if text is None:
        return {"passed": False, "reason": "no single query literal in the procedure"}
    got = ib.query(text, instance["check"].get("max_rows", 2000))
    res = compare(instance["truth"], got)
    res["query_changed"] = text.strip() != item["text"].strip()
    return res


def score(instance: dict, answer: str, ws=None, ib=None) -> dict:
    spec = instance["check"]
    if spec["type"] == "query-result":
        return check_query_result(instance, ws, ib)
    obj = last_json(answer)
    if spec["type"] == "set":
        return check_set(obj, instance["truth"], spec)
    raise ValueError(f"unknown check type {spec['type']}")
