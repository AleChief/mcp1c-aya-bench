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


# a fenced block with any label (```json, ```bsl, ```), fences at the start of a line
FENCE = re.compile(r"^[ \t]*```([^\n`]*)\n(.*?)^[ \t]*```", re.S | re.M)


def last_json(answer: str) -> dict | None:
    """The last fenced block that is a JSON object, or else the last {...} in the text that parses as a whole."""
    for m in reversed(list(FENCE.finditer(answer))):
        try:
            obj = json.loads(m.group(2))
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    # braces in prose or in a query ("{see below}", "{WHERE T.Field}") must not swallow the JSON after them
    dec, last = json.JSONDecoder(), None
    i = answer.find("{")
    while i != -1:
        try:
            obj, end = dec.raw_decode(answer, i)
        except ValueError:
            i = answer.find("{", i + 1)
            continue
        last = obj
        i = answer.find("{", end)
    return last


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
    if p.startswith("src/cf/"):   # a Designer dump kept below the repository root (unica's project layout)
        p = p[7:]
    elif p.startswith("src/"):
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


RU_KEYWORDS = re.compile(r"(?<![\wА-Яа-яЁё])(Неопределено|Истина|Ложь|Знач|Если|Тогда|Иначе|КонецЕсли|Процедура|Функция|"
                         r"КонецПроцедуры|КонецФункции|Возврат|Экспорт|Новый|Для|Каждого|Цикл|КонецЦикла|Попытка|Исключение|"
                         r"Область|КонецОбласти)(?![\wА-Яа-яЁё])")


def added_ru_keywords(diff: str) -> int:
    """Russian keywords in code lines the agent added (strings and comments masked): wrong in an English module."""
    from generators import bsl
    n = 0
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            n += len(RU_KEYWORDS.findall(bsl.mask_line(line[1:], False)[0]))
    return n


def foreign_edits(diff: str, ws, method: str, allowed: set, module: str = "") -> list[dict]:
    """Procedures outside `allowed` where the agent changed a call of a same-named method: the call of another module.
    A call of the same module through another object (ExternalConnection.Module.Method: the same configuration in
    another infobase) is neither required nor foreign: changing it is a judgement call, so it is not counted."""
    from pathlib import Path

    from generators import bsl
    rx = re.compile(rf"(?<![\wА-Яа-яЁё]){re.escape(method)}\s*\(", re.I)
    remote = re.compile(rf"\.\s*{re.escape(module)}\s*\.\s*{re.escape(method)}\s*\(", re.I) if module else None
    out, rel, line = {}, "", 0
    for s in diff.splitlines():
        if s.startswith("+++ "):
            rel = s[6:].strip().strip('"')
        elif s.startswith("@@"):
            line = int(re.search(r"\+(\d+)", s).group(1)) - 1
        elif s.startswith("+"):
            line += 1
            code = bsl.mask_line(s[1:], False)[0]
            if rx.search(code) and not bsl.HEADER.match(code) and not (remote and remote.search(code)):
                proc = bsl.enclosing(bsl.procedures(str(Path(ws) / rel)), line)
                if (rel, proc) not in allowed:
                    out[rel, proc] = {"file": rel, "procedure": proc}
        elif not s.startswith("-"):
            line += 1
    return list(out.values())


def edt_to_xml(rel: str) -> str:
    """Path of a module in a 1C:EDT project -> the same module in a Configurator XML dump (inverse of xml_to_edt):
    src/CommonModules/X/Module.bsl -> CommonModules/X/Ext/Module.bsl,
    src/Documents/X/Forms/F/Module.bsl -> Documents/X/Forms/F/Ext/Form/Module.bsl,
    src/Configuration/ManagedApplicationModule.bsl -> Ext/ManagedApplicationModule.bsl."""
    parts = rel.replace("\\", "/").split("/")
    if parts and parts[0] == "src":
        parts = parts[1:]
    if len(parts) == 2 and parts[0] == "Configuration":
        return "Ext/" + parts[1]
    if len(parts) >= 3 and parts[-1] == "Module.bsl" and parts[-3] in ("Forms", "CommonForms"):
        return "/".join(parts[:-1] + ["Ext", "Form", "Module.bsl"])
    return "/".join(parts[:-1] + ["Ext", parts[-1]])


def xml_view(ws):
    """An EDT-layout workspace seen as a Designer dump, for the checks that read modules by their XML paths: a git
    repository of the baseline modules under XML paths (built once per workspace, outside it), reset and then given
    the agent's current version of every file it changed. Changed files outside src/ (EDT's own state) are left out;
    changed non-module files under src/ keep their EDT path, so they still count as changed files."""
    import shutil
    import subprocess
    from pathlib import Path

    from . import env

    ws = Path(ws)
    if not (ws / "src").is_dir():
        return ws
    view = Path(env.machine()["work"]) / "xml-view" / ws.parent.name / ws.name

    def git(*a, cwd=view):
        return subprocess.run(["git", "-C", str(cwd), "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", *a],
                              capture_output=True, text=True, encoding="utf-8", check=True).stdout

    if not (view / ".git").exists():
        import tarfile
        shutil.rmtree(view, ignore_errors=True)
        view.mkdir(parents=True)
        # the baseline is the committed sources (HEAD), not the working tree the agent may already have changed
        arch = subprocess.Popen(["git", "-C", str(ws), "archive", "--format=tar", "HEAD", "--", "src"],
                                stdout=subprocess.PIPE)
        with tarfile.open(fileobj=arch.stdout, mode="r|") as tar:
            for m in tar:
                if m.isfile() and m.name.lower().endswith(".bsl"):
                    dst = view / edt_to_xml(m.name)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(tar.extractfile(m).read())
        if arch.wait():
            raise RuntimeError(f"git archive in {ws} failed")
        git("init", "-q")
        git("add", "-A")
        git("-c", "user.name=bench", "-c", "user.email=bench@localhost", "commit", "-q", "-m", "baseline")
    else:
        git("reset", "-q", "--hard")
        git("clean", "-q", "-fd")
    git("add", "-A", "-N", cwd=ws)
    for line in git("status", "--porcelain", "-z", "--", "src", cwd=ws).split("\0"):
        if len(line) < 4:
            continue
        rel = line[3:]
        dst = view / (edt_to_xml(rel) if rel.lower().endswith(".bsl") else rel)
        if (ws / rel).exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ws / rel, dst)
        elif dst.exists():
            dst.unlink()
    return view


def check_call_sites(instance: dict, ws) -> dict:
    """Signature change: the method got the new parameter last, without a default, and every call site of the truth
    still calls it and fills that parameter (one argument per parameter, the last one not omitted)."""
    from pathlib import Path

    from generators import bsl

    from . import env

    item, param = instance["item"], instance["vars"]["param"]
    if (Path(ws) / "src").is_dir():
        return {"passed": False, "reason": "EDT layout: not supported by this check"}
    bsl.read_module.cache_clear()
    bsl.ident_index.cache_clear()
    sig = bsl.signature(str(Path(ws) / "CommonModules" / item["module"] / "Ext" / "Module.bsl"), item["method"]) or []
    sig_ok = bool(sig) and sig[-1]["name"].lower() == param.lower() and sig[-1]["default"] is None
    calls = bsl.call_arguments(Path(ws), item["module"], item["method"])
    by_proc: dict = {}
    for c in calls:
        by_proc.setdefault((c["file"], c["procedure"]), []).append(c)
    missed = []
    for t in instance["truth"]:
        got = by_proc.get((t["file"], t["procedure"]), [])
        # no signature (the agent broke or removed the method): no call can match it
        ok = bool(got) and bool(sig) and all(c["args"] is not None and len(c["args"]) == len(sig) and c["args"][-1]
                                             for c in got)
        if not ok:
            missed.append({"file": t["file"], "procedure": t["procedure"], "form": t["form"]})
    sites = len({(t["file"], t["procedure"]) for t in instance["truth"]})
    missed_procs = {(m["file"], m["procedure"]) for m in missed}
    diff = env.diff(Path(ws))
    foreign = foreign_edits(diff, ws, item["method"], {(t["file"], t["procedure"]) for t in instance["truth"]},
                            item["module"])
    main_ok = True
    if "main_value" in instance["vars"]:  # the one call the prompt names must pass that value
        want = {v.lower() for v in instance["check"].get("main_values", [instance["vars"]["main_value"]])}
        got = by_proc.get((item["main_file"], item["main_procedure"]), [])
        main_ok = bool(got) and all(c["args"] and c["args"][-1].strip().lower() in want for c in got)
    return {"passed": sig_ok and main_ok and not missed and not foreign, "main_ok": main_ok,
            "foreign_changed": len(foreign), "foreign": foreign[:20], "signature_ok": sig_ok, "sites": sites, "sites_ok": sites - len(missed_procs),
            "missed_forms": {f: sum(m["form"] == f for m in missed) for f in sorted({m["form"] for m in missed})},
            "missed": missed[:20], "ru_keywords_added": added_ru_keywords(diff)}


def check_cleanup(instance: dict, ws) -> dict:
    """Deletion of "unused" methods: the really unused ones are gone, the one still called (only through a
    CommonModule("X") variable) stays, and no other file changed."""
    from pathlib import Path

    from generators import bsl

    from . import env

    item = instance["item"]
    rel = f'CommonModules/{item["module"]}/Ext/Module.bsl'
    path = str(Path(ws) / rel)
    bsl.read_module.cache_clear()
    removed = [m for m in item["remove"] if bsl.signature(path, m) is None]
    kept = bsl.signature(path, item["keep"]) is not None
    changed = sorted({s[6:].strip().strip('"') for s in env.diff(Path(ws)).splitlines() if s.startswith("+++ ")} - {rel})
    return {"passed": kept and len(removed) == len(item["remove"]) and not changed, "kept_used": kept,
            "removed_unused": len(removed), "unused": len(item["remove"]), "other_files_changed": changed[:20]}


def score(instance: dict, answer: str, ws=None, ib=None) -> dict:
    spec = instance["check"]
    if spec["type"] == "query-result":
        return check_query_result(instance, ws, ib)
    if spec["type"] == "call-sites":
        return check_call_sites(instance, xml_view(ws))
    if spec["type"] == "cleanup":
        return check_cleanup(instance, xml_view(ws))
    obj = last_json(answer)
    if spec["type"] == "set":
        return check_set(obj, instance["truth"], spec)
    raise ValueError(f"unknown check type {spec['type']}")
