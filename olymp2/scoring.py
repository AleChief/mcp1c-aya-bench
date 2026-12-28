"""shared answer shapes and scoring.

An adapter turns one MCP reply into the canonical answer of the question's unit, so that answers of different MCP can
be compared with the truth and with each other.

Canonical answers by unit (what an adapter's norm() must return):
    count                 int; text-count: {"lines": int} and/or {"files": int}
    name, subsystem, type, value, flag, entry, module.method
                          list[str]               'Kind.Name' where compare_key says so, else plain Name
    file                  list[str]               dump-relative path with forward slashes
    file+line             list[[file, int]]
    file+procedure        list[[file, str]]
    file+procedure+line   list[[file, str, int]]
    range                 {"start": int, "end": int} and optionally "text" (the method's lines as returned)
    text                  {"text": str}            the lines read, as returned
    bool                  {"reachable": bool, "len": int | None}
    pair                  str                      reply text; both names must be in it
Any unit: {"items": <answer as above>, "origins": ["main" | "ext" | None, ...]} when the MCP names the source of every item
          (same length and order; one string for a single answer). See score() and path_origin().
Any unit: {"not_found": True} when the MCP says explicitly that the object/method does not exist.
Any unit: "partial": "reason" beside the other keys of a dict when the MCP itself calls the answer incomplete. See partial_mark().
Return None when the reply cannot be read at all (the row becomes "unreadable" and keeps the raw text).
"""
import copy, hashlib, json, re
from pathlib import Path

# ---------------------------------------------------------------- settings of the table: change "value" here, no code
# value - действует; recommended - предложение; other - противоположный ответ для таблицы влияния; allowed - все варианты

SETTINGS = {
    "intercept_instead": {"value": "required", "recommended": "required", "other": "optional", "allowed": ("optional", "required", "error"),
        "why": "перехват &Вместо с продолжением вызова запускает исходный метод: в ответе обязателен; &Перед и &После - нет"},
    "access_texts": {"value": "optional", "recommended": "optional", "other": "required", "allowed": ("optional", "required", "error"),
        "why": "O8.2: модуль, где объект упомянут только в тексте ограничения доступа: можно назвать, можно не называть"},
    "dot_access": {"value": "optional", "recommended": "optional", "other": "required", "allowed": ("optional", "required", "error"),
        "why": "таблица, которую запрос читает через точку и не называет: можно назвать, можно не называть"},
    "tree_extra": {"value": "error", "recommended": "error", "other": "ignore", "allowed": ("error", "ignore"),
        "why": "лишние узлы дерева вызовов O7.3: ошибка, как в O7.1; ignore - сверять только первый уровень"},
    "feenlace_servers": {"value": "two", "recommended": "two", "other": "one", "allowed": ("two", "one"),
        "why": "mcp-1c: two - можно второй сервер на папке расширения (с пометкой в таблице), one - только один"},
    "two_participants": {"value": "count", "recommended": "count", "other": "skip", "allowed": ("count", "skip"),
        "why": "операции, где ответили только двое: считать; медали без верных ответов нет в любом случае"},
    "partial_answer": {"value": "scale", "recommended": "scale", "other": "content", "allowed": ("scale", "content", "error", "forgive"),
        "why": "ответ с пометкой «неполный»: scale - доля ошибки по MARK_FAULT; content - судить по содержанию; error - всегда ошибка, forgive - пропуски простить"},
    "ways": {"value": "best", "recommended": "best", "other": "first", "allowed": ("best", "first"),
        "why": "несколько способов спросить: место по лучшему, остальные показать; first - по первому, самому простому"},
    # две настройки ничьей
    "tie_speed": {"value": "on", "recommended": "on", "other": "off", "allowed": ("off", "on"),
        "why": "on - разница времени до 5 мс или 10 % считается равной, место по скорости общее (пороги TIE_MS, TIE_SHARE)"},
    "tie_errors": {"value": "share", "recommended": "share", "other": "on", "allowed": ("share", "on", "off"),
        "why": "share - при равных очках место общее; on - выше тот, у кого меньше ошибок; off - тот, кто быстрее"},
    "repeat": {"value": "require", "recommended": "require", "other": "off", "allowed": ("off", "require"),
        "why": "require - вопрос засчитан, только если верен и в основном прогоне, и в повторе r1-<участник>.json, верен в одном - ошибка; "
               "повтора нет - по основному прогону, с примечанием. off - только основной прогон"},
}
EIGHT = ("intercept_instead", "access_texts", "dot_access", "tree_extra", "feenlace_servers", "two_participants", "partial_answer", "ways")
TIE_MS, TIE_SHARE = 5, 0.10
# доля ошибки у ответа с пометкой «неполный»: полный с ложной пометкой - четверть, неполный с верной - половина. Без пометки: 0 и 1.
# Лишнее или неверное в ответе пометка не оправдывает: целая ошибка
MARK_FAULT = {"ok": 0.25, "missed": 0.5}

# The disputed items of the first three settings and the second level of O7.3 belong to a question set, so they lie beside it:
# {"items": {setting: {question id: [item, ...]}}, "tree": {question id: {"level2", "level2_origin", "optional", "optional_origin"}}}
RULE_ITEMS = {"intercept_instead": {}, "access_texts": {}, "dot_access": {}}
TREE = {}


def load_rules(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    for k in RULE_ITEMS:
        RULE_ITEMS[k] = d.get("items", {}).get(k, {})
    TREE.clear(); TREE.update(d.get("tree", {}))
    OWN_TRUTH.clear(); OWN_TRUTH.update({(sv, i): t for sv, x in d.get("own_truth", {}).items() for i, t in x.items()})


_AS_WRITTEN = {"intercept_instead": "required", "access_texts": "optional", "dot_access": "optional"}   # what the questions file says


def repeat_ready(d, sv, conf):
    """можно ли читать повтор r1-<участник>.json: файл есть и не запрещён списком repeat_wait"""
    return sv not in conf.get("repeat_wait", ()) and (Path(d) / f"r1-{sv}.json").exists()


def opts(**over):
    """{setting: value}: the values of SETTINGS, some of them replaced; an unknown name or value is an error"""
    o = {**{k: s["value"] for k, s in SETTINGS.items()}, **over}
    for k, v in o.items():
        if k not in SETTINGS:
            raise ValueError(f"no setting {k!r}: {', '.join(SETTINGS)}")
        if v not in SETTINGS[k]["allowed"]:
            raise ValueError(f"{k}={v!r}: must be one of {', '.join(SETTINGS[k]['allowed'])}")
    return o


def _move(q, item, how):
    """the item becomes required, optional or an error; its origin goes with it"""
    must = "truth" if q["truth"] is not None else "lower_bound"
    origin, seen = None, False
    for lst, org in ((must, "truth_origin"), ("truth_optional", "truth_optional_origin")):
        vals, orgs = q.get(lst) or [], q.get(org)
        for i in [i for i, x in enumerate(vals) if _key(q["unit"], x) == _key(q["unit"], item)][::-1]:
            seen = True; vals.pop(i)
            if isinstance(orgs, list):
                origin = orgs.pop(i)
    if not seen:
        raise ValueError(f"{q['id']}: {item} is not in the question, RULE_ITEMS is out of date")
    if how != "error":
        lst, org = (must, "truth_origin") if how == "required" else ("truth_optional", "truth_optional_origin")
        q[org] = (q[org] if isinstance(q.get(org), list) else [None] * len(q.get(lst) or [])) + [origin]
        q[lst] = (q.get(lst) or []) + [item]


def with_settings(q, o, tree=None):
    """the question as the settings read it: a copy, the questions file stays as it is. tree: {id: level 2} instead of TREE"""
    rules = [(k, RULE_ITEMS[k][q["id"]]) for k in RULE_ITEMS if q["id"] in RULE_ITEMS[k] and o[k] != _AS_WRITTEN[k]]
    level2 = TREE if tree is None else tree
    full = q["class"] == "call-tree" and o["tree_extra"] == "error" and q["id"] in level2
    if not rules and not full:
        return q
    q = copy.deepcopy(q)
    for k, items in rules:
        for x in items:
            _move(q, x, o[k])
    if full:                                               # both levels are the truth, so an extra node is an error as in O7.1
        two = level2[q["id"]]
        q["truth"] = q.pop("lower_bound") + two["level2"]
        if "truth_origin" not in q:                        # a set without the extension: nothing to tell apart
            q["truth_optional"] = (q.get("truth_optional") or []) + two["optional"]
            return q
        q["truth_origin"] = q["truth_origin"] + two["level2_origin"]
        soft = q.get("truth_optional") or []
        q["truth_optional_origin"] = (q.get("truth_optional_origin") or [None] * len(soft)) + two["optional_origin"]
        q["truth_optional"] = soft + two["optional"]
    return q


# ---------------------------------------------------------------- answers the MCP itself calls incomplete: one rule for all

# what the adapters write when they refuse such an answer; the answer itself is lost then
_PARTIAL_ERROR = re.compile(r"partial answer|answer is partial|\b(?:is|are|be) (?:incomplete|not complete)\b|(?:reply|list of files) is cut|there may be more")


def partial_mark(row):
    """why the answer of a run row is incomplete by the word of the MCP, else None. An adapter tells it by the key "partial"
    of its answer: {"items": [...], "partial": "reason"} or {"reachable": False, "len": None, "partial": "reason"}"""
    a = row.get("answer")
    if isinstance(a, dict) and a.get("partial"):
        return str(a["partial"])
    m = _PARTIAL_ERROR.search(str(row.get("error") or "")) if a is None else None
    return m.group(0) if m else None


def with_partial(ans, reason):
    """an answer -> the same answer with the mark partial_mark() reads. A refusal (None) and "no such object" are not lists that may
    lack something, and a mark that is there stays"""
    if not reason or ans is None or isinstance(ans, dict) and (ans.get("not_found") or ans.get("partial")):
        return ans
    return {**(ans if isinstance(ans, dict) else {"items": ans}), "partial": str(reason)[:200]}


# The truth of a question for one server whose sources differ from the dump, see METHODOLOGY.md. It belongs to a question set: rules.json,
# {"own_truth": {server: {question id: truth}}}
OWN_TRUTH = {}


def undercount(q, ans):
    """счёт меньше эталона, лишнего в нём нет"""
    return q.get("op") == "O3.6" and isinstance(ans, dict) and bool(ans) and all(k in q["truth"] and ans[k] <= q["truth"][k] for k in ans)


def judge_partial(verdict, how):
    """content, scale: the verdict stands (scale weighs it later, see places.credit); error: never right; forgive: what is missing is forgiven, an extra or wrong item is not"""
    if how == "error" and verdict == "ok" or how == "forgive" and verdict == "missed":
        return "missed" if how == "error" else "ok"
    return verdict


KIND_RU = {   # kinds as MCP may spell them in Russian; the truth uses the English names of the dump
    "Справочник": "Catalog", "Документ": "Document", "РегистрСведений": "InformationRegister",
    "РегистрНакопления": "AccumulationRegister", "РегистрБухгалтерии": "AccountingRegister",
    "РегистрРасчета": "CalculationRegister", "Перечисление": "Enum", "ОбщийМодуль": "CommonModule",
    "Обработка": "DataProcessor", "Отчет": "Report", "ПланВидовХарактеристик": "ChartOfCharacteristicTypes",
    "ПланСчетов": "ChartOfAccounts", "ПланВидовРасчета": "ChartOfCalculationTypes", "ПланОбмена": "ExchangePlan",
    "БизнесПроцесс": "BusinessProcess", "Задача": "Task", "Константа": "Constant", "ЖурналДокументов": "DocumentJournal",
    "ОпределяемыйТип": "DefinedType", "Роль": "Role", "Подсистема": "Subsystem", "ОбщаяФорма": "CommonForm",
    "ОбщаяКоманда": "CommonCommand", "РегламентноеЗадание": "ScheduledJob", "ПодпискаНаСобытие": "EventSubscription",
    "HTTPСервис": "HTTPService", "WebСервис": "WebService", "ФункциональнаяОпция": "FunctionalOption",
    "ПакетXDTO": "XDTOPackage", "Последовательность": "Sequence", "ОбщийМакет": "CommonTemplate",
    "ОбщаяКартинка": "CommonPicture", "ГруппаКоманд": "CommandGroup", "ПараметрСеанса": "SessionParameter",
    "ЭлементСтиля": "StyleItem", "ОбщийРеквизит": "CommonAttribute", "КритерийОтбора": "FilterCriterion",
    "ХранилищеНастроек": "SettingsStorage", "ПараметрФункциональныхОпций": "FunctionalOptionsParameter",
    "Стиль": "Style", "Язык": "Language", "НумераторДокументов": "DocumentNumerator", "WSСсылка": "WSReference",
    "СервисИнтеграции": "IntegrationService", "Бот": "Bot", "Интерфейс": "Interface",
    "ВнешнийИсточникДанных": "ExternalDataSource",
}
MANAGER_RU = {   # collection managers of Russian code (Справочники.X) -> kind; the plural changes the stem of most words
    "Справочники": "Catalog", "Документы": "Document", "Перечисления": "Enum", "Отчеты": "Report", "Обработки": "DataProcessor",
    "РегистрыСведений": "InformationRegister", "РегистрыНакопления": "AccumulationRegister",
    "РегистрыБухгалтерии": "AccountingRegister", "РегистрыРасчета": "CalculationRegister",
    "ПланыВидовХарактеристик": "ChartOfCharacteristicTypes", "ПланыСчетов": "ChartOfAccounts",
    "ПланыВидовРасчета": "ChartOfCalculationTypes", "ПланыОбмена": "ExchangePlan", "БизнесПроцессы": "BusinessProcess",
    "Задачи": "Task", "Константы": "Constant", "ЖурналыДокументов": "DocumentJournal", "Последовательности": "Sequence",
    "КритерииОтбора": "FilterCriterion", "ХранилищаНастроек": "SettingsStorage",
    "ВнешниеИсточникиДанных": "ExternalDataSource",
}
DIR_KIND = {   # dump folder -> kind
    "Catalogs": "Catalog", "Documents": "Document", "InformationRegisters": "InformationRegister",
    "AccumulationRegisters": "AccumulationRegister", "AccountingRegisters": "AccountingRegister",
    "CalculationRegisters": "CalculationRegister", "Enums": "Enum", "CommonModules": "CommonModule",
    "DataProcessors": "DataProcessor", "Reports": "Report", "ChartsOfCharacteristicTypes": "ChartOfCharacteristicTypes",
    "ChartsOfAccounts": "ChartOfAccounts", "ChartsOfCalculationTypes": "ChartOfCalculationTypes",
    "ExchangePlans": "ExchangePlan", "BusinessProcesses": "BusinessProcess", "Tasks": "Task", "Constants": "Constant",
    "DocumentJournals": "DocumentJournal", "DefinedTypes": "DefinedType", "Roles": "Role", "Subsystems": "Subsystem",
    "CommonForms": "CommonForm", "CommonCommands": "CommonCommand", "ScheduledJobs": "ScheduledJob",
    "EventSubscriptions": "EventSubscription", "HTTPServices": "HTTPService", "WebServices": "WebService",
    "FunctionalOptions": "FunctionalOption", "XDTOPackages": "XDTOPackage", "Sequences": "Sequence",
    "CommonTemplates": "CommonTemplate", "FilterCriteria": "FilterCriterion", "SettingsStorages": "SettingsStorage",
    "CommonAttributes": "CommonAttribute", "SessionParameters": "SessionParameter", "WSReferences": "WSReference",
    "StyleItems": "StyleItem", "CommonPictures": "CommonPicture", "Languages": "Language", "Styles": "Style",
    "FunctionalOptionsParameters": "FunctionalOptionsParameter", "Interfaces": "Interface",
    "ExternalDataSources": "ExternalDataSource", "IntegrationServices": "IntegrationService", "Bots": "Bot",
}
KIND_DIR = {v: k for k, v in DIR_KIND.items()}
_KIND_RU_CF = {k.casefold().replace("ё", "е"): v for k, v in KIND_RU.items()}
_MANAGER_RU_CF = {k.casefold().replace("ё", "е"): v for k, v in MANAGER_RU.items()}
_SUF_RU = ("НаборЗаписей", "МенеджерЗаписи", "КлючЗаписи", "Менеджер", "Ссылка", "Объект", "Выборка", "Список", "Запись")


def ru_kind(k):
    """a Russian kind word as 1C code may write it (any letter case, е/ё, with a type suffix) -> the English kind, else None"""
    c = str(k).casefold().replace("ё", "е")
    if c in _KIND_RU_CF:
        return _KIND_RU_CF[c]
    for suf in _SUF_RU:
        s = suf.casefold()
        if c.endswith(s) and c[: -len(s)] in _KIND_RU_CF:
            return _KIND_RU_CF[c[: -len(s)]]
    return None


def ru_manager(k):
    """'Справочники' / 'справочники' -> 'Catalog', else None"""
    return _MANAGER_RU_CF.get(str(k).casefold().replace("ё", "е"))


def camel_ru(name):
    """the words of a Cyrillic or mixed identifier that a "capital + small letters" split loses: abbreviations
    (СуммаНДС -> ндс, НДСРасчет -> ндс) and Latin capitals before a Cyrillic letter (XMLСтроку -> xml).
    An ASCII name has none."""
    return {x.lower() for x in re.findall(r"[A-Z]+(?=[А-ЯЁа-яё])|[А-ЯЁ]+(?=[А-ЯЁ][а-яё]|[A-Za-z\d_]|\b)", str(name))}


def has_words(name, words):
    """every asked word is a whole CamelCase word of the name, as in the ground truth"""
    got = {x.lower() for x in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[А-ЯЁ]?[а-яё]+", str(name))} | camel_ru(name)
    return {x.lower() for x in words} <= got


def kind_name(s):
    """'Справочник.X' / 'CatalogRef.X' / 'Catalog.X' -> 'Catalog.X'"""
    s = str(s).strip()
    k, _, n = s.partition(".")
    k = ru_kind(k) or k
    for suf in ("Ref", "Object", "Manager", "RecordSet", "Selection", "List", "RecordKey", "RecordManager"):
        if k.endswith(suf) and k[: -len(suf)] in KIND_DIR:
            k = k[: -len(suf)]
    return f"{k}.{n}" if n else k


def rel_path(p, ws=None):
    """absolute or backslashed path -> dump-relative 'Catalogs/X/Ext/ManagerModule.bsl'"""
    p = str(p).replace("\\", "/")
    if ws:
        w = str(ws).replace("\\", "/").rstrip("/") + "/"
        if p.lower().startswith(w.lower()):
            p = p[len(w):]
    m = re.search(r"(?:^|/)((?:%s)/.+)$" % "|".join(DIR_KIND), p)
    if m:
        p = m.group(1)
    elif p.startswith("Configuration.xml") or p.startswith("Ext/"):
        pass
    return p.lstrip("./")


def sha_lines(text):
    text = str(text).replace("\r\n", "\n")
    if text.endswith("\n"):            # one line terminator is not a line; blank lines inside the range stay (as the ground truth)
        text = text[:-1]
    lines = [l.rstrip() for l in text.split("\n")] if text else []
    return hashlib.sha1("\n".join(lines).encode("utf-8")).hexdigest(), len(lines)


def jparse(t):
    """the first JSON value in a reply text (MCP often wrap JSON in text), else None"""
    t = (t or "").strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    for i, ch in enumerate(t):
        if ch in "[{":
            try:
                return json.JSONDecoder().raw_decode(t[i:])[0]
            except Exception:
                continue
    return None


# ---------------------------------------------------------------- scoring

# classes asking to search, not to describe a named object: an explicit "not found" equals an empty result
SEARCH_CLASSES = {"list-by-prefix", "attr-where", "text", "text-regex", "text-scoped", "text-in-proc", "text-all-of",
                  "xml-text", "proc-words", "object-by-name", "regions", "definition", "semantic"}
SET_UNITS = {"name", "subsystem", "type", "value", "flag", "entry", "module.method", "file", "file+line",
             "file+procedure", "file+procedure+line"}


def _key(unit, x):
    if unit in ("file+line", "file+procedure", "file+procedure+line"):
        x = list(x) if isinstance(x, (list, tuple)) else [x]
        out = [rel_path(x[0]).casefold()]
        for v in x[1:]:
            out.append(int(v) if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()) else str(v).casefold())
        return tuple(out)
    if unit == "file":
        return rel_path(x).casefold()
    return str(x).strip().casefold()


def _prep(q, items):
    """the comparison rules, see METHODOLOGY.md"""
    ck = q.get("compare_key", "")
    if q["class"] == "xml-text":                           # the dump's service file is not configuration text
        items = [i for i in items if not str(i).endswith("ConfigDumpInfo.xml")]
    if q["class"] == "role-objects":                       # rights on the configuration itself are not compared
        items = [i for i in items if not str(i).startswith("Configuration.")]
    if "только .bsl" in ck or (q["unit"] == "file+line" and q["class"].startswith("text")):   # text classes: XML dropped
        items = [i for i in items if str(i[0] if isinstance(i, (list, tuple)) else i).lower().endswith(".bsl")]
    if ck.startswith("set('Kind.Name')") or "Kind.Name" in ck or q["unit"] == "subsystem":
        items = [kind_name(i) if q["unit"] != "subsystem" else str(i).replace("Subsystem.", "").replace(".Subsystem.", "/")
                 for i in items]
    return items


# ---------------------------------------------------------------- where the answer comes from: main configuration / extension

ORIGINS = ("main", "ext")
# folders that hold extension sources next to the main dump; compared without case, only ABOVE the dump's own folders
# (Catalogs/X/Ext/ObjectModule.bsl is a main file: its Ext lies below Catalogs)
EXT_DIRS = {"ext", "cfe", "extension", "extensions", "configurationextensions"}
_DUMP_ROOT = re.compile(r"(?:^|/)(?:(?:%s)/.+|Ext/[^/]+\.bsl|Configuration\.xml)$" % "|".join(DIR_KIND))
FILE_UNITS = {"file", "file+line", "file+procedure", "file+procedure+line"}


def path_origin(p, ws=None):
    """'ext' when the path leads into an extension folder, else None. A path without the mark is NOT 'main': adapters
    cut paths with rel_path(), which drops the folder. Call it on the raw path, before rel_path().
    An absolute path outside ws is not judged: its upper folders belong to the machine, not to the dump."""
    p = str(p).replace("\\", "/")
    w = str(ws).replace("\\", "/").rstrip("/") + "/" if ws else None
    if w and p.lower().startswith(w.lower()):
        p = p[len(w):]
    if re.match(r"[A-Za-z]:/|/", p):
        return None
    m = _DUMP_ROOT.search(p)
    return "ext" if m and any(s.casefold() in EXT_DIRS for s in p[: m.start()].split("/")) else None


def unwrap(ans):
    """{"items": answer, "origins": [...]} -> (answer, origins); any other answer -> (answer, None)"""
    if isinstance(ans, dict) and "items" in ans:
        return ans["items"], ans.get("origins")
    return ans, None


def _answer_origins(unit, ans, origins):
    """-> (origin told for every item or None, problem or None). ans is a list here."""
    if isinstance(origins, str):
        origins = [origins]
    if origins is not None:
        if not isinstance(origins, list) or len(origins) != len(ans):
            return [None] * len(ans), f"answer: origins do not fit the {len(ans)} items"
        return [o if o in ORIGINS else None for o in origins], None
    if unit not in FILE_UNITS:
        return [None] * len(ans), None
    told = [path_origin(x[0] if isinstance(x, (list, tuple)) and x else x) for x in ans]
    if "ext" in told:                                      # the MCP marks extension files here, so the rest is main
        told = [o or "main" for o in told]
    return told, None


def _keyed(q, items, origins):
    """[(key, origin)] after the comparison rules, which may drop an item: one by one, to keep the pairs"""
    return [(_key(q["unit"], y), o) for x, o in zip(items, origins) for y in _prep(q, [x])]


def _forbidden_hit(q, ans):
    """the forbidden values of a trap that the answer does contain"""
    bad = (q.get("trap") or {}).get("forbidden") if isinstance(q.get("trap"), dict) else None
    if bad is None or ans is None or (isinstance(ans, dict) and ans.get("not_found")):
        return []
    bad, unit = bad if isinstance(bad, list) else [bad], q["unit"]
    if unit in SET_UNITS:
        A = {_key(unit, x) for x in _prep(q, ans if isinstance(ans, list) else [ans])}
        return [b for b in bad if {_key(unit, x) for x in _prep(q, [b])} & A]
    if unit in ("text", "pair"):
        txt = ans.get("text", "") if isinstance(ans, dict) and "text" in ans else ans
        txt = txt if isinstance(txt, str) else json.dumps(txt, ensure_ascii=False)
        return [b for b in bad if str(b).casefold() in txt.casefold()]
    out = []
    for b in bad:                                          # count, range, bool: a value or the named fields of the answer
        if isinstance(b, dict):
            hit = isinstance(ans, dict) and bool(b) and all(k in ans and ans[k] == v for k, v in b.items())
        elif unit == "bool":
            hit = isinstance(ans, dict) and bool(ans.get("reachable")) == bool(b)
        else:
            hit = b in ans.values() if isinstance(ans, dict) else ans == b
        if hit:
            out.append(b)
    return out


def _show(k):
    return list(k) if isinstance(k, tuple) else k


def _by_origin(q, ans, origins, verdict):
    """the fields added to a verdict when the question has truth_origin"""
    t, to, unit = q["truth"], q["truth_origin"], q["unit"]
    out = {"by_origin": {o: {"found": 0, "total": 0} for o in ORIGINS}, "forbidden_hit": _forbidden_hit(q, ans),
           "missing_by_origin": {o: [] for o in ORIGINS}, "origin_told": "n/a"}
    by, miss = out["by_origin"], out["missing_by_origin"]
    gone = ans is None or (isinstance(ans, dict) and ans.get("not_found"))
    truth = q.get("lower_bound") if t is None else t
    if truth is None:                                      # no truth at all: nothing to divide
        return out
    if not isinstance(truth, list):                        # one answer, one origin
        if to is None:                                     # a missing object belongs to neither
            return out
        if unit == "count" and isinstance(to, dict):       # {"main": n, "ext": m}: one number of both parts, not divided
            return out
        if to not in ORIGINS:
            return {**out, "origin_error": f"question: truth_origin {to!r} for a single answer"}
        ok = verdict == "ok"
        by[to] = {"found": int(ok), "total": 1}
        if not ok:
            miss[to] = [t]
        if ok and not gone:
            told = [origins] if isinstance(origins, str) else origins
            if told is None and isinstance(ans, dict):
                told = [path_origin(ans.get("path") or ans.get("file") or "")]
            told = told if isinstance(told, list) and len(told) == 1 else [None]
            out["origin_told"] = "yes" if told[0] == to else "no"
            if told[0] in ORIGINS and told[0] != to:
                out["origin_wrong"] = 1
        return out
    if not isinstance(to, list) or len(to) != len(truth) or any(o not in ORIGINS for o in to):
        return {**out, "origin_error": f"question: truth_origin does not fit the truth ({len(truth)} items)"}
    T = set(_keyed(q, truth, to))
    a = [] if gone else ans if isinstance(ans, list) else [ans]
    told, problem = _answer_origins(unit, a, origins)
    A = _keyed(q, a, told)
    if problem:
        out["origin_error"] = problem
    both = {k for k, o in T if o == "main"} & {k for k, o in T if o == "ext"}
    have = {}                                              # key -> origins told by its occurrences in the answer
    for k, o in A:
        have.setdefault(k, []).append(o)
    found = {(k, o) for k, o in T if k in have and (k not in both or o in have[k])}
    for k in both & set(have):                             # the same key in both: an unmarked occurrence is main first, then ext
        free = [o for o in ORIGINS if o not in have[k]]
        found |= {(k, o) for o in free[: have[k].count(None)]}
    for k, o in sorted(T, key=str):
        by[o]["total"] += 1
        if (k, o) in found:
            by[o]["found"] += 1
        elif len(miss[o]) < 10:
            miss[o].append(_show(k))
    # is the source clear: only items whose origin is known are checked (truth and optional), extras are not
    opt, oo = q.get("truth_optional") or [], q.get("truth_optional_origin")
    if opt and oo is not None and (not isinstance(oo, list) or len(oo) != len(opt)):
        out["origin_error"] = f"question: truth_optional_origin does not fit truth_optional ({len(opt)} items)"
        oo = None
    known = {}
    for k, o in list(T) + _keyed(q, opt, oo or [None] * len(opt)):
        if o in ORIGINS:
            known.setdefault(k, set()).add(o)
    checked = [(k, o) for k, o in A if k in known]
    if checked:
        wrong = sum(o is not None and o not in known[k] for k, o in checked)
        out["origin_told"] = "yes" if not wrong and all(o is not None for _, o in checked) else "no"
        if wrong:
            out["origin_wrong"] = wrong
    return out


def score(q, ans):
    """the verdict of _verdict(); a question with truth_origin also gets by_origin {"main"|"ext": {found, total}},
    forbidden_hit [values], missing_by_origin {"main"|"ext": first 10}, origin_told yes | no | n/a, and when it happens
    origin_wrong (items with the wrong source named) and origin_error (unusable origins; the verdict still stands)"""
    ans, origins = unwrap(ans)
    if isinstance(ans, dict) and "partial" in ans:         # a mark, not a part of the answer: see partial_mark()
        ans = {k: v for k, v in ans.items() if k != "partial"}
    s = _verdict(q, ans)
    return {**s, **_by_origin(q, ans, origins, s["verdict"])} if "truth_origin" in q else s


def _verdict(q, ans):
    """-> dict(verdict, found, total, extra, note). verdicts: ok | missed | extra | WRONG | silent | unreadable | n/a"""
    t = q["truth"]; unit = q["unit"]
    if ans is None:
        return {"verdict": "unreadable"}
    if isinstance(t, dict) and t.get("not_found"):
        if isinstance(ans, dict) and ans.get("not_found"):
            return {"verdict": "ok", "note": "explicit not found"}
        empty = ans in ([], {}, "", 0) or (isinstance(ans, dict) and not any(ans.values()))
        return {"verdict": "silent" if empty else "WRONG", "note": "empty without a not-found signal" if empty else "answer for a missing object"}
    if isinstance(ans, dict) and ans.get("not_found"):
        if t == [] and q["class"] in SEARCH_CLASSES:
            return {"verdict": "ok", "note": "search: not found = nothing found"}
        return {"verdict": "WRONG", "note": "says not found, the object exists"}
    if t is None and not q.get("lower_bound"):
        return {"verdict": "n/a", "note": "no truth: compared between MCP"}
    if unit == "count":
        if isinstance(t, dict):        # text-count: {lines, files}; an MCP counting matches, not lines, is compared by files
            a = ans if isinstance(ans, dict) else {"lines": ans}
            hit = [k for k in ("lines", "files") if k in a and a[k] == t.get(k)]
            return {"verdict": "ok" if hit else "WRONG", "note": f"answer {a}, truth {t}"}
        return {"verdict": "ok" if ans == t else "WRONG", "note": f"answer {ans}, truth {t}"}
    if unit == "pair":
        txt = json.dumps(ans, ensure_ascii=False) if not isinstance(ans, str) else ans
        hit = [v for v in t.values() if v.casefold() in txt.casefold()]
        return {"verdict": "ok" if len(hit) == len(t) else ("missed" if hit else "WRONG"), "found": len(hit), "total": len(t)}
    if unit == "range":
        if not isinstance(ans, dict):
            return {"verdict": "unreadable"}
        if "start" in ans:
            ok = ans.get("start") == t["start"] and ans.get("end") == t["end"]
        else:
            ok = sha_lines(ans.get("text", ""))[0] == t["sha1"]
        return {"verdict": "ok" if ok else "WRONG", "note": f"answer {ans.get('start')}-{ans.get('end')}, truth {t['start']}-{t['end']}"}
    if isinstance(t, dict) and t.get("out_of_range"):
        gone = (isinstance(ans, dict) and (ans.get("out_of_range") or not ans.get("text"))) or ans in ("", [])
        return {"verdict": "ok" if gone else "WRONG", "note": f"range outside the file ({t.get('lines_total')} lines)"}
    if unit == "text":
        txt = ans.get("text", "") if isinstance(ans, dict) else ans
        h, n = sha_lines(txt)
        if h != t["sha1"] and t.get("lines") == n + 1:      # the ground truth splits on "\n": a final newline adds an empty line
            h = sha_lines(str(txt).rstrip("\r\n") + "\n\n")[0]
        return {"verdict": "ok" if h == t["sha1"] else "WRONG", "note": f"{n} lines, truth {t['lines']}"}
    if unit == "bool":
        if not isinstance(ans, dict):
            return {"verdict": "unreadable"}
        ok = bool(ans.get("reachable")) == bool(t["reachable"])
        if ok and t["reachable"]:
            ln = ans.get("len")
            if "max_len" in t and ln is not None:
                ok = ln <= t["max_len"]
            if "min_len" in t and ln is not None:
                ok = ln == t["min_len"]
        return {"verdict": "ok" if ok else "WRONG", "note": f"answer {ans}, truth {t}"}
    if unit in SET_UNITS:
        a = ans if isinstance(ans, list) else [ans]
        lb = q.get("lower_bound")
        truth = lb if (t is None and lb) else (t if isinstance(t, list) else [t])
        A = {_key(unit, x) for x in _prep(q, a)}
        T = {_key(unit, x) for x in _prep(q, truth)}
        O = {_key(unit, x) for x in _prep(q, q.get("truth_optional") or [])} - T   # named or not: neither a miss nor an extra
        found, extra = len(A & T), len(A - T - O)
        if t is None and lb:                                   # lower bound: everything in it must be found
            return {"verdict": "ok" if found == len(T) else "missed", "found": found, "total": len(T), "extra": extra,
                    "note": "lower bound"}
        if q["class"] in ("proc-words",):                      # ranking class: recall of the truth, some extras are tolerated
            if not T:                                          # no procedure has all the words: any pair is wrong
                v = "ok" if not A else "WRONG"
            else:
                v = "ok" if found == len(T) else ("missed" if found else "WRONG")
                if A and extra / len(A) > 0.5:                 # more than half of the answer is noise
                    v = {"ok": "extra", "missed": "WRONG"}.get(v, v)
            return {"verdict": v, "found": found, "total": len(T), "extra": extra}
        v = "ok" if found == len(T) and not extra else "missed" if not extra else "extra" if found == len(T) else "WRONG"
        if not T and not A:
            v = "ok"
        return {"verdict": v, "found": found, "total": len(T), "extra": extra,
                "missing": [list(x) if isinstance(x, tuple) else x for x in sorted(T - A, key=str)][:10],
                "extras": [list(x) if isinstance(x, tuple) else x for x in sorted(A - T - O, key=str)][:10]}
    return {"verdict": "n/a", "note": f"unit {unit} not scored"}


def canon_for_compare(q, ans):
    """answer reduced to a comparable frozen value: used to check agreement between MCP"""
    ans = unwrap(ans)[0]
    if ans is None:
        return None
    if isinstance(ans, dict) and ans.get("not_found"):
        return ("not_found",)
    if q["unit"] in SET_UNITS and isinstance(ans, list):
        return tuple(sorted({_key(q["unit"], x) for x in _prep(q, ans)}, key=str))
    if q["unit"] == "text":
        return sha_lines(ans.get("text", "") if isinstance(ans, dict) else ans)
    return json.dumps(ans, sort_keys=True, ensure_ascii=False)
