"""Server answers without an agent: each frozen task's question goes straight to the server tool meant for it.

The agent sessions measure what a user gets; this block measures the server alone. The same frozen instance gives the
question and the reference, so both results line up per task:

  server complete + agent solved      both work
  server complete + agent failed      the agent or its route to the server failed
  server incomplete + agent solved    the agent made up for the server (with its own search), paying time and tokens
  server incomplete + agent failed    the server gap cost the task

No model is involved, so the result does not depend on the day, the model or the wording, and repeats exactly.

Per question the probe records recall against the reference (the main number), how many returned items are not in it
(``extra``: namesakes, text hits of the same word), whether the server said the list was cut, and the raw text.
A server with no tool for a question gets ``tool: null``; that is a finding too (the agent has to search on its own).
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

CALLER_TASKS = ("find.callers", "find-2.callers-namesakes", "regress.callers-via-variable",
                "regress.callers-by-name-string", "impact.add-parameter",
                "impact.add-parameter-common-name", "impact.add-parameter-implicit")
WRITE_EVENTS = {"BeforeWrite", "OnWrite", "ПередЗаписью", "ПриЗаписи"}


@dataclass
class Question:
    instance: str
    kind: str                 # callers | subscriptions | definition | members
    vars: dict
    truth: list               # reference items, shape depends on kind
    note: str = ""


@dataclass
class Answer:
    tool: str | None
    args: dict = field(default_factory=dict)
    found: int = 0            # reference items the answer contains
    total: int = 0            # reference size
    extra: int = 0            # returned items outside the reference
    truncated: bool = False
    warned: bool = False      # the reply itself says the asked object is not in the index
    error: str = ""
    seconds: float = 0.0
    missed: list = field(default_factory=list)
    raw: str = ""
    items: list = field(default_factory=list)   # returned items in reply order, for the stability checks

    @property
    def recall(self) -> float | None:
        return None if self.tool is None or self.error else (self.found / self.total if self.total else 1.0)


def questions(inst: dict) -> list[Question]:
    """Questions a frozen instance asks of a server; query tasks ask none (the answer is code, not a search result)."""
    task, iid, v = inst["task"], inst["instance"], inst.get("vars", {})
    if task in CALLER_TASKS:
        return [Question(iid, "callers", {"module": v["module"], "method": v["method"]}, inst["truth"])]
    if task == "impact.remove-unused":
        # the risky claim is "nobody calls it": ask about the method that is in fact used
        it = inst["item"]
        return [Question(iid, "callers", {"module": it["module"], "method": it["keep"]}, inst["truth"],
                         "the listed method that is still used")]
    if task in ("find.write-subscriptions", "find-2.document-subscriptions", "regress.subscriptions-via-type"):
        return [Question(iid, "subscriptions", {"object": v["object"], **({"skind": v["kind"]} if "kind" in v else {})},
                         [t["subscription"] for t in inst["truth"]])]
    if task == "regress.definition-by-name":
        return [Question(iid, "definition", {"name": v["name"]}, inst["truth"])]
    if task == "regress.kind-naming":
        it = inst["item"]
        return [Question(iid, "members", {"kind": it["kind"], "name": it["name"], "spelled": it["spelled"]},
                         sorted(inst["truth"]))]
    return []


# ---------------------------------------------------------------- feenlace: module keys of search_code -> dump paths

RU_KIND = {
    "Catalogs": "Справочник", "Documents": "Документ", "DocumentJournals": "ЖурналДокументов",
    "AccumulationRegisters": "РегистрНакопления", "InformationRegisters": "РегистрСведений",
    "AccountingRegisters": "РегистрБухгалтерии", "CalculationRegisters": "РегистрРасчета",
    "ChartsOfCharacteristicTypes": "ПланВидовХарактеристик", "ChartsOfAccounts": "ПланСчетов",
    "ChartsOfCalculationTypes": "ПланВидовРасчета", "DataProcessors": "Обработка", "Reports": "Отчет",
    "Enums": "Перечисление", "CommonModules": "ОбщийМодуль", "CommonForms": "ОбщаяФорма",
    "CommonCommands": "ОбщаяКоманда", "ExchangePlans": "ПланОбмена", "BusinessProcesses": "БизнесПроцесс",
    "Tasks": "Задача", "SettingsStorages": "ХранилищеНастроек", "Constants": "Константа",
    "WebServices": "WebСервис", "HTTPServices": "HTTPСервис", "FilterCriteria": "КритерийОтбора",
}
RU_MODULE = {"Module.bsl": "Модуль", "ManagerModule.bsl": "МодульМенеджера", "ObjectModule.bsl": "МодульОбъекта",
             "RecordSetModule.bsl": "МодульНабораЗаписей", "ValueManagerModule.bsl": "МодульМенеджераЗначения",
             "CommandModule.bsl": "МодульКоманды"}


def feenlace_key(path: str) -> str:
    """Dump path of a module -> the key feenlace prints for it, e.g. Documents/X/Forms/F/Ext/Form/Module.bsl ->
    Документ.X.Форма.F.МодульФормы. Unknown shapes return the path itself (they then never match, which shows up
    as a miss, not as a crash)."""
    p = path.replace("\\", "/").split("/")
    kind = RU_KIND.get(p[0])
    if not kind or len(p) < 4:
        return path
    if p[0] == "CommonForms":                       # CommonForms/X/Ext/Form/Module.bsl
        return f"{kind}.{p[1]}.МодульФормы"
    if p[0] == "CommonCommands":                    # CommonCommands/X/Ext/CommandModule.bsl
        return f"{kind}.{p[1]}.МодульКоманды"
    if p[2] == "Forms":                             # Kind/X/Forms/F/Ext/Form/Module.bsl
        return f"{kind}.{p[1]}.Форма.{p[3]}.МодульФормы"
    if p[2] == "Commands":                          # Kind/X/Commands/C/Ext/CommandModule.bsl
        return f"{kind}.{p[1]}.Команда.{p[3]}.МодульКоманды"
    return f"{kind}.{p[1]}.{RU_MODULE.get(p[-1], p[-1])}"


FEEN_HIT = re.compile(r"^### `([^`]+)` \(строка (\d+)\)", re.M)
FEEN_COUNT = re.compile(r"строк с совпадениями: (\d+)")


def feenlace_hits(text: str) -> list[tuple[str, int]]:
    return [(k, int(n)) for k, n in FEEN_HIT.findall(text)]


# ---------------------------------------------------------------- per-server ways to ask

def _json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


def ask(client, server_id: str, q: Question, repo: str = "default", available: set | None = None) -> Answer:
    """``available``: the tools this build lists; a tool it lacks is "no tool", not an error."""
    fn = ASK.get((server_id, q.kind))
    if fn is None:
        return Answer(tool=None, total=truth_size(q))
    tool, args, score = fn(q, repo)
    if available is not None and tool not in available:
        return Answer(tool=None, total=truth_size(q))
    t = time.perf_counter()
    r = _fetch(client, server_id, q.kind, tool, args)
    a = Answer(tool=tool, args=args, total=truth_size(q), seconds=round(time.perf_counter() - t, 2), raw=r.text)
    if r.is_error or r.timed_out or r.protocol_error:
        a.error = ("timeout" if r.timed_out else r.protocol_error or r.text or "error")[:300]
        return a
    try:
        score(q, r.text, a)
    except (KeyError, TypeError, ValueError, AttributeError) as e:   # a reply of an unexpected shape is a result too
        a.error = f"unparsed reply: {type(e).__name__}: {e}"
    return a


NO_SUCH = "ZzqNoSuchName"
HINT_KEYS = ("hint", "note", "message", "suggestion")
HINT_WORDS = re.compile(r"не найден|ничего не найдено|попробуйте|уточните|not found|no match|try ", re.I)


def _call_scored(client, server_id: str, tool: str, args: dict, score, q: Question, all_pages: bool = True) -> Answer:
    r = _fetch(client, server_id, q.kind, tool, args, all_pages)
    a = Answer(tool=tool, args=args, raw=r.text)
    if r.is_error or r.timed_out or r.protocol_error:
        a.error = ("timeout" if r.timed_out else r.protocol_error or r.text or "error")[:300]
        return a
    try:
        score(q, r.text, a)
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        a.error = f"unparsed reply: {type(e).__name__}: {e}"
    return a


def _has_hint(text: str) -> bool:
    """An empty answer explains itself: a hint/note field in JSON, or words saying nothing matched and what to try."""
    d = _json(text)
    if isinstance(d, dict) and RLM_MARK in str(d.get("stdout") or ""):
        try:
            d = _rlm_result(text)
        except ValueError:
            pass
    if isinstance(d, dict):
        nested = [v for v in d.values() if isinstance(v, dict)]
        if any(isinstance(x.get(k), str) and x.get(k).strip() for x in [d, *nested] for k in HINT_KEYS):
            return True
    return bool(HINT_WORDS.search(text))


# the small-limit check runs on the same questions for every server: "who calls" questions whose reference holds more
# places than the limit (not on the length of the server's own answer, which made the count differ between servers)
PREFIX_KINDS = ("callers",)


def _with_limit(tool: str, args: dict, small: int) -> dict | None:
    """The same call with a small limit, or None when the call has no limit to set."""
    if "limit" in args:
        return {**args, "limit": small}
    if tool == "rlm_execute" and "limit=2000" in args.get("code", ""):     # the limit is an argument inside the code
        return {**args, "code": args["code"].replace("limit=2000", f"limit={small}")}
    if tool == "unica.view":                                               # a node collection pages by offset/limit
        return {**args, "limit": small}
    return None


def stability(client, server_id: str, q: Question, base: Answer, repo: str = "default", small: int = 3) -> dict:
    """Invariants of one answer, borrowed from the rlm bench idea list:

    repeat  - the same call again returns the same items in the same order;
    prefix  - with a small limit the items are the head of the full answer, and the server says the list was cut;
    empty   - a name that exists nowhere gives no items, and the reply says so instead of a bare empty list
              (a bare zero is what an agent takes for "nobody calls it").
    A check that does not apply (no limit argument, too few items, a members question) is left out of the dict.
    """
    out: dict = {}
    if base.tool is None or base.error:
        return out
    tool, args, score = ASK[(server_id, q.kind)](q, repo)
    rep = _call_scored(client, server_id, tool, args, score, q)
    out["repeat"] = "error" if rep.error else "same" if rep.items == base.items else "differs"
    cut_args = _with_limit(tool, args, small) if q.kind in PREFIX_KINDS and truth_size(q) > small else None
    if cut_args is not None and len(base.items) <= small:
        out["prefix"] = "short"     # the full answer itself is no longer than the limit: nothing to cut
    elif cut_args is not None:
        cut = _call_scored(client, server_id, tool, cut_args, score, q, all_pages=False)
        if cut.error:
            out["prefix"] = "error"
        else:
            head = base.items[:len(cut.items)]
            out["prefix"] = ("head" if cut.items == head else "subset" if set(cut.items) <= set(base.items)
                             else "differs")
            out["cut_signalled"] = cut.truncated
    if q.kind in ("callers", "definition", "subscriptions"):
        key = {"callers": "method", "definition": "name", "subscriptions": "object"}[q.kind]
        nq = Question(q.instance, q.kind, {**q.vars, key: NO_SUCH}, [])
        ntool, nargs, nscore = ASK[(server_id, q.kind)](nq, repo)
        r = _fetch(client, server_id, q.kind, ntool, nargs)
        if r.timed_out or r.protocol_error:
            out["empty"] = "error"
        else:
            e = Answer(tool=ntool)
            if not r.is_error:
                try:
                    nscore(nq, r.text, e)
                except (KeyError, TypeError, ValueError, AttributeError):
                    pass
            out["empty"] = "items" if e.items else "hint" if (r.is_error or _has_hint(r.text)) else "bare"
            out["empty_reply"] = r.text[:300]
    return out


def truth_size(q: Question) -> int:
    """Distinct reference items: a caller procedure with two call lines is one caller."""
    if q.kind in ("callers", "definition"):
        return len({(t["file"], t["procedure"]) for t in q.truth})
    return len(set(q.truth))


def _spelled(q: Question) -> str:
    """Object name as asked: lower case by the task, another spelling when a variant probe sets ``name_as``."""
    return q.vars.get("name_as") or q.vars["name"].lower()


def _skind(q: Question) -> str:
    """Kind word of the subscriptions question: ``Document`` unless a variant probe asks otherwise."""
    return q.vars.get("skind", "Document")


def _callers_set(q: Question) -> set:
    return {(t["file"], t["procedure"]) for t in q.truth}


def _score_set(a: Answer, truth: set, got: list) -> None:
    a.items = list(dict.fromkeys(got))
    got = set(a.items)
    a.total = len(truth)
    a.found = len(truth & got)
    a.extra = len(got - truth)
    a.missed = sorted(map(list, truth - got)) if truth and isinstance(next(iter(truth)), tuple) else sorted(truth - got)


# code-index-mcp (servers/regsorm)

def _ci_callers(q, repo):
    def score(q, text, a):
        d = _json(text)
        lst = d["result"]
        got = [(x["path"], x["caller"]) for x in lst if "path" in x and "caller" in x]
        a.truncated = bool(d.get("truncated"))
        _score_set(a, _callers_set(q), got)
    return "get_callers", {"function_name": q.vars["method"], "repo": repo, "limit": 2000}, score


def _ci_callers_target(q, repo):
    # stand workaround: get_callers has no filter by the called method's module, its graph has one - the edges of
    # proc_call_graph carry the resolved callee key, so a read-only SQL picks the callers of exactly that method
    def score(q, text, a):
        r = _json(text)["result"]
        got = [tuple(x[0].split("::", 1)) for x in r["rows"] if "::" in x[0] and not x[0].startswith("event::")]
        a.truncated = bool(r.get("truncated"))
        _score_set(a, _callers_set(q), got)
    key = f'CommonModules/{q.vars["module"]}/Ext/Module.bsl::{q.vars["method"]}'
    return ("bsl_sql", {"repo": repo, "sql": "SELECT DISTINCT caller_proc_key FROM proc_call_graph "
                        "WHERE callee_proc_key = ?1 COLLATE NOCASE ORDER BY caller_proc_key",
                        "params": [key], "limit": 5000}, score)


def _ci_callers_glob(q, repo):
    # 1.20.0+: the server's own filter by the file the called method is defined in
    tool, args, score = _ci_callers(q, repo)
    return tool, {**args, "callee_path_glob": f'CommonModules/{q.vars["module"]}/Ext/Module.bsl'}, score


def _ci_subscriptions(q, repo):
    def score(q, text, a):
        r = _json(text)["result"]
        a.warned = any("source_not_found" in str(w) for w in r.get("warnings") or [])
        got = [s["name"] for s in r["subscriptions"] if s.get("event") in WRITE_EVENTS]
        a.truncated = bool(r.get("truncated")) or r.get("complete") is False
        _score_set(a, set(q.truth), got)
    return ("get_event_subscriptions", {"source": f"{_skind(q)}.{q.vars['object']}", "repo": repo, "limit": 2000},
            score)


def _ci_definition(q, repo):
    def score(q, text, a):
        r = _json(text)["result"]
        got = [(f["file_path"], f["name"]) for f in r.get("functions", [])
               if re.search(r"\b(Export|Экспорт)\b", f.get("args") or "")]
        _score_set(a, {(t["file"], t["procedure"]) for t in q.truth}, got)
    return "find_symbol", {"name": q.vars["name"], "repo": repo}, score


def _ci_members(q, repo):
    def score(q, text, a):
        r = _json(text)["result"]
        # header attributes and tabular sections sit one level down: result.attributes.{attributes,tabular_sections}
        body = r["attributes"] if isinstance(r.get("attributes"), dict) else r
        got = [x["name"] for key in ("attributes", "tabular_sections") for x in body.get(key) or []]
        _score_set(a, set(q.truth), got)
    # the task spells the name in lower case; the kind is given as a user would type it
    return ("get_object_structure", {"full_name": f"{q.vars['kind']}.{_spelled(q)}", "repo": repo},
            score)


# feenlace (servers/feenlace): no call graph, no subscriptions tool; the dump-side tools are search_code and
# metadata_summary (get_object_structure needs a live 1C base, which the bench does not run)

def _fl_callers(q, repo):
    def score(q, text, a):
        seq = feenlace_hits(text)
        hits = set(seq)
        a.items = list(dict.fromkeys(seq))
        # a caller procedure counts as found when the hits include one of its call lines from the reference
        lines: dict[tuple, set] = {}
        for t in q.truth:
            lines.setdefault((t["file"], t["procedure"]), set()).add((feenlace_key(t["file"]), t["line"]))
        hit_proc = {p for p, ls in lines.items() if ls & hits}
        a.total = len(lines)
        a.found = len(hit_proc)
        a.extra = len(hits - set().union(*lines.values())) if lines else len(hits)
        a.missed = sorted(list(p) for p in lines if p not in hit_proc)
        m = FEEN_COUNT.search(text)
        a.truncated = bool(m and int(m.group(1)) > len(hits))
    return "search_code", {"query": q.vars["method"], "mode": "exact", "limit": 500}, score


def _fl_callers_word(q, repo):
    # the same question in regex mode: the name as a whole word followed by a call bracket. exact mode is a literal
    # substring by the tool's own description, so it also matches longer names that contain the asked one
    tool, args, score = _fl_callers(q, repo)
    rx = rf"(?i)(^|[^0-9A-Za-z\x{{0400}}-\x{{04FF}}_]){re.escape(q.vars['method'])}\s*\("
    return tool, {**args, "query": rx, "mode": "regex"}, score


def _fl_definition(q, repo):
    def score(q, text, a):
        keys = [k for k, _ in feenlace_hits(text)]
        truth = {feenlace_key(t["file"]) for t in q.truth}
        _score_set(a, truth, keys)
    rx = rf"(?i)^\s*(procedure|function|процедура|функция)\s+{re.escape(q.vars['name'])}\s*\("
    return "search_code", {"query": rx, "mode": "regex", "limit": 100}, score


def _fl_members(q, repo):
    def score(q, text, a):
        if "```json" not in text:
            raise ValueError("no JSON block: " + text[:200].replace("\n", " "))
        d = json.loads(text[text.index("```json") + 7:text.rindex("```")])
        got = [x["name"] for x in d.get("attributes") or []] + [x["name"] for x in d.get("table_parts") or []]
        _score_set(a, set(q.truth), got)
    return ("metadata_summary", {"kind": "object", "object_type": q.vars["kind"], "name": _spelled(q)},
            score)


def _fl_subscriptions(q, repo):
    # since main 9ec70e3 (15.12.2026); older builds have no such tool. The reply carries one ```json block
    def score(q, text, a):
        if "```json" not in text:
            raise ValueError("no JSON block: " + text[:200].replace("\n", " "))
        d = json.loads(text[text.index("```json") + 7:text.rindex("```")])
        got = [x["name"] for x in d.get("subscriptions") or [] if x.get("event") in WRITE_EVENTS]
        _score_set(a, set(q.truth), got)
    return "find_event_subscriptions", {"name": q.vars["object"], "object_type": _skind(q)}, score


# EDT-MCP (servers/edt-mcp): runs inside 1C:EDT over HTTP; the ERP WE dump is imported as EDT project EDT_PROJECT.
# Replies are Markdown; paths are EDT layout (src/CommonModules/X/Module.bsl), mapped to the dump layout by norm_path.
# No tool answers "subscriptions of an object" directly: that kind stays "no tool", as for unica.

EDT_PROJECT = "ERPWE"
EDT_INCOMPLETE = re.compile(r"complete[^\n|]*:\s*\**\s*no\b|scan incomplete|incomplete|time-limit|budget"
                            r"|search stopped|row limit was reached|limit reached|at least \d+", re.I)


def _edt_norm(path: str) -> str:
    from bench.check import norm_path
    return norm_path(path)


def _md_rows(text: str) -> list[list[str]]:
    """Cells of every Markdown table row (header and separator rows dropped)."""
    out = []
    for line in text.splitlines():
        t = line.strip()
        if not (t.startswith("|") and t.endswith("|")) or set(t) <= set("|-: "):
            continue
        out.append([c.strip().strip("`") for c in t[1:-1].split("|")])
    return [r for r in out if not (r and r[0] in ("#", "Name", "Имя"))]


def _edt_callers(q, repo):
    def score(q, text, a):
        got = []
        for r in _md_rows(text):
            if len(r) >= 4 and r[0].isdigit():
                got.append((_edt_norm(r[1]), r[2].lower()))
        truth = {(_edt_norm(f), p.lower()) for f, p in _callers_set(q)}
        a.truncated = bool(EDT_INCOMPLETE.search(text))
        _score_set(a, truth, got)
    return ("get_method_call_hierarchy", {"projectName": EDT_PROJECT, "modulePath": f"CommonModules/{q.vars['module']}/Module.bsl",
                                          "methodName": q.vars["method"], "direction": "callers", "limit": 500}, score)


def _edt_definition(q, repo):
    def score(q, text, a):
        got = []
        for line in text.splitlines():
            m = re.match(r"\s*-?\s*`?([^`:]+\.bsl):(\d+):", line)
            if m:
                got.append(_edt_norm(m.group(1)))
        a.truncated = bool(EDT_INCOMPLETE.search(text))
        _score_set(a, {_edt_norm(t["file"]) for t in q.truth}, got)
    rx = rf"(?i)^\s*(procedure|function|процедура|функция)\s+{re.escape(q.vars['name'])}\s*\("
    return ("search_in_code", {"projectName": EDT_PROJECT, "query": rx, "isRegex": True, "outputMode": "lines",
                               "limit": 100, "waitSeconds": 25}, score)


def _edt_members(q, repo):
    def score(q, text, a):
        # full view: header attributes are the rows of the "### Attributes" table; each tabular section is a
        # "#### Name" heading under "### Tabular Sections", with tables of its own that are not members
        got, sec = [], None
        lines = text.splitlines()
        for k, line in enumerate(lines):
            t = line.strip()
            h3 = re.match(r"###\s+(.+?)\s*$", t) if not t.startswith("####") else None
            if h3:
                name = h3.group(1).lower()
                sec = "a" if name in ("attributes", "реквизиты") else "t" if name in ("tabular sections", "табличные части") else None
                continue
            if sec == "t":
                h4 = re.match(r"####\s+(.+?)\s*$", t)
                if h4:
                    got.append(h4.group(1).strip("`"))
            elif sec == "a" and t.startswith("|"):
                # the header row is the one followed by the |---| separator; an attribute may be called "Name"
                nxt = lines[k + 1].strip() if k + 1 < len(lines) else ""
                cells = [c.strip().strip("`") for c in t[1:-1].split("|")]
                if cells and cells[0] and not set(cells[0]) <= set("-: ") and not re.match(r"^\|[\s|:-]+\|$", nxt):
                    got.append(cells[0])
        _score_set(a, set(q.truth), got)
    return ("get_metadata_details", {"projectName": EDT_PROJECT, "objectFqns": [f"{q.vars['kind']}.{_spelled(q)}"], "full": True},
            score)


# rlm-tools-bsl (servers/rlm): one tool runs Python with the server's helpers inside a session (rlm_start). The
# question names the helper the README points to for it; the code prints the helper's result as one JSON line.

RLM_MARK = "@@probe@@"


RLM_PIECE = 8000   # rlm cuts stdout at about 16 KB: a long result is kept in the session and read in pieces


def _rlm_code(call: str) -> str:
    return (f"import json\n_probe_s = json.dumps({call}, default=str)\n"
            f"print({RLM_MARK!r} + json.dumps({{'probe_len': len(_probe_s)}}))")


def _rlm_result(text: str):
    d = _json(text)
    if isinstance(d, dict) and isinstance(d.get("result"), str):      # some clients wrap the payload
        d = _json(d["result"])
    if not isinstance(d, dict):
        raise ValueError("unexpected reply: " + text[:200])
    out = d.get("stdout") or ""
    line = next((x for x in out.splitlines() if x.startswith(RLM_MARK)), None)
    if line is None:
        raise ValueError("no result line: " + (d.get("error") or out)[:300])
    return json.loads(line[len(RLM_MARK):])


def _rlm_start(client, ws) -> str:
    r = client.call("rlm_start", {"query": "probe", "path": str(ws), "domains": []}, timeout=600)
    d = _json(r.text)
    if isinstance(d, dict) and isinstance(d.get("result"), str):
        d = _json(d["result"])
    if r.is_error or not isinstance(d, dict) or not d.get("session_id"):
        raise RuntimeError("rlm_start failed: " + r.text[:300])
    return d["session_id"]


def _rlm_callers(q, sid):
    def score(q, text, a):
        r = _rlm_result(text)
        got = [(c["file"], c["caller_name"]) for c in r.get("callers") or []]
        a.truncated = bool((r.get("_meta") or {}).get("has_more"))
        # the module was not matched: rows are found by the bare name and the reply says so
        a.warned = (r.get("_meta") or {}).get("target_exact") is False
        _score_set(a, _callers_set(q), got)
    # rlm cuts a long stdout: keep only the fields the score reads
    call = (f"(lambda v: {{'callers': [{{'file': c['file'], 'caller_name': c['caller_name']}} for c in v.get('callers') or []], "
            f"'_meta': v.get('_meta'), 'hint': v.get('hint')}})"
            f"(find_callers_context({q.vars['method']!r}, module_hint={q.vars['module']!r}, limit=2000))")
    return "rlm_execute", {"session_id": sid, "code": _rlm_code(call)}, score


def _rlm_subscriptions(q, sid):
    def score(q, text, a):
        r = _rlm_result(text)
        rows = r.get("subscriptions", []) if isinstance(r, dict) else r
        got = [x["name"] for x in rows if x.get("event") in WRITE_EVENTS]
        a.truncated = bool(isinstance(r, dict) and (r.get("has_more") or r.get("truncated")))
        _score_set(a, set(q.truth), got)
    # rlm cuts a long stdout: keep only the fields the score reads
    call = (f"[{{k: x.get(k) for k in ('name', 'event', 'scope')}} for x in "
            f"(lambda v: v.get('subscriptions', []) if isinstance(v, dict) else v)"
            f"(find_event_subscriptions({(_skind(q) + '.' + q.vars['object'])!r}))]")
    return "rlm_execute", {"session_id": sid, "code": _rlm_code(call)}, score


def _rlm_definition(q, sid):
    def score(q, text, a):
        r = _rlm_result(text)
        # the rows carry no name: they are definitions of the asked name, compared without case
        got = [(d["file"], q.vars["name"].lower()) for d in r.get("definitions") or [] if d.get("is_export")]
        a.truncated = bool(r.get("truncated"))
        _score_set(a, {(t["file"], t["procedure"].lower()) for t in q.truth}, got)
    call = f"find_definition({q.vars['name']!r}, limit=200)"
    return "rlm_execute", {"session_id": sid, "code": _rlm_code(call)}, score


def _rlm_members(q, sid):
    def score(q, text, a):
        r = _rlm_result(text)
        if r.get("error"):
            raise ValueError(str(r["error"])[:300])
        got = [x["name"] for key in ("attributes", "tabular_sections") for x in r.get(key) or []]
        _score_set(a, set(q.truth), got)
    call = f"get_object_full_structure({(q.vars['kind'] + '.' + _spelled(q))!r})"
    return "rlm_execute", {"session_id": sid, "code": _rlm_code(call)}, score


# unica (servers/unica): addresses like main:Document.X.Module.Manager.Method.P.Body#L313; search pages by cursor

UNICA_PLURAL = {"ChartOfAccounts": "ChartsOfAccounts", "ChartOfCharacteristicTypes": "ChartsOfCharacteristicTypes",
                "ChartOfCalculationTypes": "ChartsOfCalculationTypes", "BusinessProcess": "BusinessProcesses",
                "FilterCriterion": "FilterCriteria"}
UNICA_MODULE = {"Manager": "ManagerModule.bsl", "Object": "ObjectModule.bsl", "RecordSet": "RecordSetModule.bsl",
                "ValueManager": "ValueManagerModule.bsl"}
UNICA_APP = {"Session": "SessionModule.bsl", "ManagedApplication": "ManagedApplicationModule.bsl",
             "ExternalConnection": "ExternalConnectionModule.bsl", "OrdinaryApplication": "OrdinaryApplicationModule.bsl"}


def unica_path(at: str) -> str:
    """unica module address -> dump path. Unknown shapes return the address itself (a miss, not a crash)."""
    p = at.split(":", 1)[-1].split(".")
    if p[0] == "Configuration" and len(p) >= 3 and p[1] == "Module":
        return f"Ext/{UNICA_APP.get(p[2], p[2])}"
    if len(p) < 2:
        return at
    kind, name, rest = p[0], p[1], p[2:]
    kinds = UNICA_PLURAL.get(kind, kind + "s")
    if kind == "CommonForm":
        return f"CommonForms/{name}/Ext/Form/Module.bsl"
    if kind == "CommonCommand":
        return f"CommonCommands/{name}/Ext/CommandModule.bsl"
    if not rest or rest == ["Module"]:
        return f"{kinds}/{name}/Ext/Module.bsl"
    if len(rest) == 1 and rest[0] + ".bsl" in UNICA_MODULE.values():   # a symbol hit: Document.X.ManagerModule
        return f"{kinds}/{name}/Ext/{rest[0]}.bsl"
    if rest[0] == "Module" and len(rest) == 2 and rest[1] in UNICA_MODULE:
        return f"{kinds}/{name}/Ext/{UNICA_MODULE[rest[1]]}"
    if rest[0] == "Form" and len(rest) >= 2:
        return f"{kinds}/{name}/Forms/{rest[1]}/Ext/Form/Module.bsl"
    if rest[0] == "Command" and len(rest) >= 2:
        return f"{kinds}/{name}/Commands/{rest[1]}/Ext/CommandModule.bsl"
    return at


def unica_place(at: str) -> tuple[str, str] | None:
    """Match address -> (dump path, procedure), or None for a match outside a method."""
    if ".Method." not in at:
        return None
    mod, rest = at.split(".Method.", 1)
    return unica_path(mod), re.split(r"[.#]", rest, maxsplit=1)[0]


def _unica_cursor(d: dict) -> str | None:
    for box in (d.get("page") or {}, d):
        for k, v in box.items():
            if "cursor" in k.lower() and isinstance(v, str) and v:
                return v
    return None


def _unica_pages(text: str) -> list[dict]:
    d = _json(text)
    return d["pages"] if isinstance(d, dict) and "pages" in d else [d]


def _unica_matches(text: str) -> tuple[list[dict], bool]:
    pages = _unica_pages(text)
    rows = []
    for m in (m for pg in pages for m in ((pg.get("data") or {}).get("matches") or [])):
        if "hits" not in m:
            rows.append(m)
            continue
        # 0.18.0, role "symbol": one entry per provider, the definitions are its hits (module path + symbol name)
        for h in m.get("hits") or []:
            path = (h.get("location") or {}).get("metadataPath")
            if path and h.get("symbol"):
                rows.append({"at": f"main:{path}.Method.{h['symbol']}"})
    return rows, _unica_cursor(pages[-1]) is not None


def _unica_callers(q, repo):
    def score(q, text, a):
        rows, more = _unica_matches(text)
        got = [x for x in (unica_place(m.get("at", "")) for m in rows) if x]
        a.truncated = more
        _score_set(a, _callers_set(q), got)
    return "unica.search", {"query": q.vars["method"], "ignoreCase": True, "limit": 50}, score


def _unica_callers_graph(q, repo):
    """unica 0.18.0: the Caller branch of the method node, the call its own code-search skill names for "who calls"."""
    def score(q, text, a):
        pages = _unica_pages(text)
        rows = [it for pg in pages for it in ((pg.get("data") or {}).get("items") or [])]
        total = max([(pg.get("data") or {}).get("total") or 0 for pg in pages] or [0])
        a.truncated = total > len(rows)
        _score_set(a, _callers_set(q), [x for x in (unica_place(it.get("at", "")) for it in rows) if x])
    return "unica.view", {"at": f"main:CommonModule.{q.vars['module']}.Method.{q.vars['method']}.Caller"}, score


def _unica_definition(q, repo):
    def score(q, text, a):
        rows, more = _unica_matches(text)
        got = [(f, p.lower()) for f, p in (x for x in (unica_place(m.get("at", "")) for m in rows) if x)
               if p.lower() == q.vars["name"].lower()]
        a.truncated = more
        _score_set(a, {(t["file"], t["procedure"].lower()) for t in q.truth}, got)
    return "unica.search", {"query": q.vars["name"], "role": "symbol", "ignoreCase": True, "limit": 50}, score


def _unica_members(q, repo):
    def score(q, text, a):
        d = _json(text)
        if not d.get("collections") and not d.get("node", {}).get("ok", True):
            raise ValueError(str(d.get("node"))[:300])
        # 0.18.0 puts the synonym into "title": the name is the last part of the address
        got = [it.get("at", "").rsplit(".", 1)[-1] or it.get("title")
               for c in d.get("collections") or [] for it in (c.get("data") or {}).get("items") or []]
        _score_set(a, set(q.truth), got)
    return "unica.view", {"at": f"main:{q.vars['kind']}.{q.vars.get('name_as') or q.vars['name']}"}, score


def _unica_call(client, tool, args):
    """unica 0.18.0 answers in structuredContent; the text block is empty or holds only the summary line, while the
    adapters read text."""
    from dataclasses import replace
    r = client.call(tool, args, timeout=600)
    if r.structured and not isinstance(_json(r.text or ""), dict):
        r = replace(r, text=json.dumps(r.structured, ensure_ascii=False))
    return r


def _unica_fetch_members(client, tool, args, all_pages=True):
    """The object's node lists its branches; attributes and tabular sections are collections read page by page."""
    from dataclasses import replace
    r = _unica_call(client, tool, args)
    node = _json(r.text) if r.ok else None
    if not isinstance(node, dict):
        return r
    cols = []
    for b in (node.get("data") or {}).get("branches") or []:
        at = b.get("at", "")
        if at.rsplit(".", 1)[-1] in ("Attribute", "TabularSection") or b.get("kind") in ("Attribute", "TabularSection"):
            off = 0
            while True:
                c = _unica_call(client, tool, {"at": at, "offset": off, "limit": 50})
                cd = _json(c.text) if c.ok else None
                if not isinstance(cd, dict):
                    break
                cols.append(cd)
                n = len((cd.get("data") or {}).get("items") or [])
                off += n
                if not n or off >= ((cd.get("data") or {}).get("total") or 0):
                    break
    return replace(r, text=json.dumps({"node": node, "collections": cols}, ensure_ascii=False))


def _unica_fetch_pages(client, tool, args, all_pages=True):
    from dataclasses import replace
    pages, cur, off, r = [], None, 0, None
    for _ in range(200):
        r = _unica_call(client, tool, {**args, **({"cursor": cur} if cur else {}), **({"offset": off} if off else {})})
        if not r.ok:
            return r
        d = _json(r.text)
        if not isinstance(d, dict):
            return r
        pages.append(d)
        cur = _unica_cursor(d)
        data = d.get("data") or {}
        # a search pages by cursor, a collection of a node (callers, relations) by offset
        n = len(data.get("items") or [])
        off = off + n if n and not cur and off + n < (data.get("total") or 0) else 0
        if not (cur or off) or not all_pages:
            break
    return replace(r, text=json.dumps({"pages": pages}, ensure_ascii=False))


def _fetch(client, server_id: str, kind: str, tool: str, args: dict, all_pages: bool = True):
    f = FETCH.get((server_id, kind)) or FETCH.get(server_id)
    if f is None:
        return client.call(tool, args, timeout=600)
    return f(client, tool, args, all_pages)


def _rlm_fetch(client, tool, args, all_pages=True):
    """The code keeps the result in the session and prints its length; the pieces are read by further calls and
    joined. An error the helper raises comes back as text, not as a tool error: mark it as one."""
    from dataclasses import replace
    r = client.call(tool, args, timeout=600)
    if r.ok:
        try:
            head = _rlm_result(r.text)
        except ValueError:
            head = None
        if isinstance(head, dict) and "probe_len" in head:
            parts = []
            for i in range(0, head["probe_len"], RLM_PIECE):
                c = client.call(tool, {**args, "code": f"print({RLM_MARK!r} + _probe_s[{i}:{i + RLM_PIECE}])"},
                                timeout=600)
                d = _json(c.text) or {}
                if isinstance(d.get("result"), str):
                    d = _json(d["result"]) or {}
                line = next((x for x in (d.get("stdout") or "").splitlines() if x.startswith(RLM_MARK)), None)
                if not c.ok or line is None:
                    return replace(c, is_error=True)
                parts.append(line[len(RLM_MARK):])
            r = replace(r, text=json.dumps({"stdout": RLM_MARK + "".join(parts)}))
        try:
            _rlm_result(r.text)
        except ValueError:
            return replace(r, is_error=True)
    return r


ASK = {
    ("regsorm", "callers"): _ci_callers,
    ("regsorm", "subscriptions"): _ci_subscriptions,
    ("regsorm", "definition"): _ci_definition,
    ("regsorm", "members"): _ci_members,
    # "+target" versions: the callers question goes to the call graph filtered by the called method's module
    ("regsorm+target", "callers"): _ci_callers_target,
    ("regsorm+target", "subscriptions"): _ci_subscriptions,
    ("regsorm+target", "definition"): _ci_definition,
    ("regsorm+target", "members"): _ci_members,
    # "+glob": the callers question with callee_path_glob (code-index-mcp 1.20.0 and later)
    ("regsorm+glob", "callers"): _ci_callers_glob,
    ("regsorm+glob", "subscriptions"): _ci_subscriptions,
    ("regsorm+glob", "definition"): _ci_definition,
    ("regsorm+glob", "members"): _ci_members,
    ("edt-mcp", "callers"): _edt_callers,
    ("edt-mcp", "definition"): _edt_definition,
    ("edt-mcp", "members"): _edt_members,
    ("feenlace", "callers"): _fl_callers,
    ("feenlace", "definition"): _fl_definition,
    ("feenlace", "members"): _fl_members,
    ("feenlace", "subscriptions"): _fl_subscriptions,
    # "+word": callers through regex with word boundaries instead of the exact (substring) mode
    ("feenlace+word", "callers"): _fl_callers_word,
    ("feenlace+word", "definition"): _fl_definition,
    ("feenlace+word", "members"): _fl_members,
    ("feenlace+word", "subscriptions"): _fl_subscriptions,
    ("rlm", "callers"): _rlm_callers,
    ("rlm", "subscriptions"): _rlm_subscriptions,
    ("rlm", "definition"): _rlm_definition,
    ("rlm", "members"): _rlm_members,
    ("unica", "callers"): _unica_callers,
    ("unica", "definition"): _unica_definition,
    ("unica", "members"): _unica_members,
    # "+graph": the callers question goes to the call graph (unica 0.18.0 and later); plain "unica" asks the text search
    ("unica+graph", "callers"): _unica_callers_graph,
    ("unica+graph", "definition"): _unica_definition,
    ("unica+graph", "members"): _unica_members,
}
FETCH = {"unica": _unica_fetch_pages, ("unica", "members"): _unica_fetch_members, "rlm": _rlm_fetch,
         "unica+graph": _unica_fetch_pages, ("unica+graph", "members"): _unica_fetch_members}
# servers that answer inside a session: opened once per probe, its id goes where other servers take a repo name
START = {"rlm": _rlm_start}
END = {"rlm": "rlm_end"}
# feenlace builds its search index after start and answers with an error until it is ready
READY = {"feenlace": {"tool": "search_code", "args": {"query": "Procedure"}},
         "feenlace+word": {"tool": "search_code", "args": {"query": "Procedure"}},
         "unica": {"tool": "unica.search", "args": {"query": "Procedure", "role": "symbol", "limit": 1}}}


# ---------------------------------------------------------------- run and report

def load_frozen(dirs: list[Path]) -> list[dict]:
    out = []
    for d in dirs:
        for f in sorted(Path(d).glob("*.json")):
            out.append(json.loads(f.read_text(encoding="utf-8")))
    return out


def probe(server_id: str, version: str, config_id: str, instances: list[dict], mask: str, log=print,
          checks: bool = False, cost: dict | None = None, ask_as: str | None = None) -> list[dict]:
    """``cost`` (if given) is filled with what the server costs before its first answer: the index build recorded by
    the runner (index.done: seconds, bytes), daemon start, connection, and the wait until the first useful answer."""
    from . import env
    from .mcp_client import connect
    qs = [q for inst in instances for q in questions(inst)]
    s = env.Server(server_id, version, config_id)
    # adapter set: a "+target" version asks the callers question through the call graph (stand workaround)
    ask_id = server_id + "+target" if "+target" in version and (server_id + "+target", "callers") in ASK else server_id
    ask_id = ask_as or ask_id
    label = f"{version} [{ask_as}]" if ask_as else version
    done = s.home / "index.done"
    from .run import prepare_workspace
    prepare_workspace(s, log)
    if not done.exists():   # a server the agent series never prepared on this workspace: build as the runner does
        from .fetch import verify, fetch_agent
        from .run import ensure_index
        verify(server_id, version)
        if s.v.get("agent"):
            fetch_agent(server_id, version)
        s.export_secrets()
        ensure_index(s, mask, log)
    cost = cost if cost is not None else {}
    cost.update({"server": server_id, "version": version, "mask": mask,
                 "index": json.loads(done.read_text(encoding="utf-8")) if done.exists() else None})
    t0 = time.perf_counter()
    s.start_daemon(mask)
    cost["daemon_s"] = round(time.perf_counter() - t0, 1)
    e = s.mcp_entry()
    rows = []
    try:
        t0 = time.perf_counter()
        with connect(e) as c:
            c.initialize()
            available = {t["name"] for t in c.list_tools()}
            cost["connect_s"] = round(time.perf_counter() - t0, 1)
            ready = READY.get(server_id)
            if ready:   # servers that index on start answer with an error until the index is built
                for _ in range(600):
                    if not c.call(ready["tool"], ready["args"], timeout=300).is_error:
                        break
                    time.sleep(1)
            cost["ready_s"] = round(time.perf_counter() - t0, 1)
            for q in qs:
                # rlm allows 25 rlm_execute calls per session: a question and its checks get a session of their own
                repo = START[server_id](c, s.ws) if server_id in START else "default"
                a = ask(c, ask_id, q, repo, available)
                rows.append({"server": server_id, "version": label, "instance": q.instance, "kind": q.kind,
                             "vars": q.vars, "tool": a.tool, "args": a.args, "found": a.found, "total": a.total,
                             "recall": a.recall, "extra": a.extra, "truncated": a.truncated, "error": a.error,
                             "seconds": a.seconds, "missed": a.missed[:20], "raw": a.raw[:20000]})
                if "first_answer_s" not in cost:
                    cost["first_answer_s"] = a.seconds
                if checks:
                    rows[-1]["stability"] = stability(c, ask_id, q, a, repo)
                if server_id in START:
                    c.call(END[server_id], {"session_id": repo}, timeout=60)
                log(f"{server_id} {label} {q.instance} {q.kind}: "
                    + ("no tool" if a.tool is None else a.error[:80] if a.error else f"{a.found}/{a.total} extra {a.extra}"))
    finally:
        s.stop_daemon()
    return rows


def table(rows: list[dict]) -> str:
    """Markdown: one line per question, one column per server version: found/total (+extra)."""
    cols = sorted({(r["server"], r["version"]) for r in rows})
    by = {(r["instance"], r["kind"], r["server"], r["version"]): r for r in rows}
    keys = sorted({(r["instance"], r["kind"]) for r in rows})

    def cell(r):
        if r is None:
            return ""
        if r["tool"] is None:
            return "нет инструмента"
        if r["error"]:
            return "ошибка"
        s = f"{r['found']}/{r['total']}"
        if r["extra"]:
            s += f" (+{r['extra']})"
        return s + (" обрезано" if r["truncated"] else "")

    out = ["| Задача | Вопрос | " + " | ".join(f"{s} {v}" for s, v in cols) + " |",
           "|---|---|" + "---|" * len(cols)]
    for inst, kind in keys:
        out.append(f"| {inst} | {kind} | " + " | ".join(cell(by.get((inst, kind, s, v))) for s, v in cols) + " |")
    tot = []
    for s, v in cols:
        rs = [r for r in rows if r["server"] == s and r["version"] == v and r["tool"] and not r["error"]]
        f, t = sum(r["found"] for r in rs), sum(r["total"] for r in rs)
        tot.append(f"{f}/{t} ({100 * f // t if t else 0} %)")
    out.append("| **Итого** | | " + " | ".join(tot) + " |")
    out.append("\nЯчейка: найдено из эталона; (+N) - возвращено сверх эталона (одноимённые методы других модулей, "
               "текстовые совпадения того же слова); «обрезано» - сервер сам сообщил, что список неполный.")
    return "\n".join(out)


STAB_COLS = (("repeat", {"same": "да", "differs": "НЕТ"}), ("prefix", {"head": "да", "subset": "подмножество",
             "differs": "НЕТ", "short": "ответ короче лимита"}), ("cut_signalled", {True: "да", False: "НЕТ"}), ("empty", {"hint": "с подсказкой",
             "bare": "пустой", "items": "НАШЁЛ"}))


def stability_table(rows: list[dict]) -> str:
    """Per server version: how many questions pass each invariant, of those where it applies."""
    cols = sorted({(r["server"], r["version"]) for r in rows if "stability" in r})
    if not cols:
        return ""
    out = ["| Проверка | " + " | ".join(f"{s} {v}" for s, v in cols) + " |", "|---|" + "---|" * len(cols)]
    names = {"repeat": "повтор даёт тот же список", "prefix": "ответ с малым limit - начало полного",
             "cut_signalled": "обрезку сервер называет", "empty": "несуществующее имя"}
    for key, labels in STAB_COLS:
        cells = []
        for s, v in cols:
            vals = [r["stability"].get(key) for r in rows
                    if r["server"] == s and r["version"] == v and key in r.get("stability", {})]
            cnt = {}
            for x in vals:
                lab = labels.get(x, str(x))
                cnt[lab] = cnt.get(lab, 0) + 1
            cells.append(", ".join(f"{k} {n}" for k, n in sorted(cnt.items())) or "-")
        out.append(f"| {names[key]} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def cost_table(costs: list[dict]) -> str:
    out = ["| Сервер | Индекс, с | Индекс, МиБ | Запуск демона, с | Подключение, с | Готов к ответу, с | Первый ответ, с |",
           "|---|---|---|---|---|---|---|"]
    for c in sorted(costs, key=lambda c: (c["server"], c["version"])):
        ix = c.get("index") or {}
        mib = f"{ix['bytes'] / 2**20:.0f}" if ix.get("bytes") else "-"
        out.append(f"| {c['server']} {c['version']} | {ix.get('seconds', '-')} | {mib} | {c.get('daemon_s', '-')} | "
                   f"{c.get('connect_s', '-')} | {c.get('ready_s', '-')} | {c.get('first_answer_s', '-')} |")
    return "\n".join(out)
