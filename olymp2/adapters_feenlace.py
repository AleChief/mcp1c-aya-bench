"""mcp-1c (feenlace) adapters for the second olympiad. In the comments mc is mcp-1c.

Replies are markdown. metadata_summary / find_event_subscriptions carry one ```json block; search_code prints one
section per hit: "### `<module key>` (строка N)", "Файл в выгрузке `<path>`", then a ```bsl snippet of lines
N-2..N+2; the header says "строк с совпадениями: M" (exact/regex) or "модулей с совпадениями: M" (smart).
search_code (1.25.1+c2de900, the same in 1.30.1) has limit <= 500, a path filter and offset paging: a cut reply ends with "Показано 500 из N
строк. Повторите тот же поиск с offset=500. Чтобы сузить поиск, укажите path и начните с offset=0." search_paged() follows
that hint; a reply that is still shorter than its count (page cap) is noted in TRUNC below.
"""
import itertools, json, re
from pathlib import Path
import scoring as w
import layout as lay

LIMIT = 500
KIND_RU = dict(w.KIND_RU, **{
    "ОбщаяКартинка": "CommonPicture", "ГруппаКоманд": "CommandGroup", "ПараметрСеанса": "SessionParameter",
    "ЭлементСтиля": "StyleItem", "ОбщийРеквизит": "CommonAttribute", "КритерийОтбора": "FilterCriterion",
    "ХранилищеНастроек": "SettingsStorage", "ПараметрФункциональныхОпций": "FunctionalOptionsParameter",
    "Стиль": "Style", "Язык": "Language", "НумераторДокументов": "DocumentNumerator", "WSСсылка": "WSReference",
    "СервисИнтеграции": "IntegrationService", "Бот": "Bot", "Интерфейс": "Interface",
    "ВнешнийИсточникДанных": "ExternalDataSource"})
REF_KINDS = {"CatalogRef": "Catalog", "DocumentRef": "Document", "EnumRef": "Enum",
             "ChartOfCharacteristicTypesRef": "ChartOfCharacteristicTypes", "ChartOfAccountsRef": "ChartOfAccounts",
             "ExchangePlanRef": "ExchangePlan", "BusinessProcessRef": "BusinessProcess", "TaskRef": "Task",
             "ChartOfCalculationTypesRef": "ChartOfCalculationTypes"}
RU_OF = {v: k for k, v in w.KIND_RU.items()}      # every kind: Russian code names them all
RU_MANAGER = {v: k for k, v in w.MANAGER_RU.items()}
# the type suffixes of Russian code: СправочникСсылка.X, РегистрСведенийНаборЗаписей.X
RU_SUFFIX = "|".join(w._SUF_RU + ("ТабличнаяЧастьСтрока", "ТабличнаяЧасть", "МенеджерЗначения"))
QUERY_KINDS = ["Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister",
               "ChartOfCharacteristicTypes", "ChartOfAccounts", "Enum", "Constant", "DocumentJournal", "ExchangePlan",
               "BusinessProcess", "Task"]
NB = r"[^\pL\d_]"            # RE2: not an identifier character (Cyrillic included)
HEADER_RX = re.compile(r"^[ \t]*(?:Async[ \t]+|Асинх[ \t]+)?(?:Procedure|Function|Процедура|Функция)[ \t]+([\wА-Яа-яЁё]+)[ \t]*\(", re.I)
FAIL = "Операция не выполнена"


# ---------------------------------------------------------------- reply parsing

def md_json(t):
    t = t or ""
    if "```json" not in t:
        return None
    i = t.index("```json") + 7
    j = t.index("```", i)
    return json.loads(t[i:j])


def fail_reason(t):
    """the reason of a failed call ("❌ Операция не выполнена" + ``` block), else None"""
    if FAIL not in (t or ""):
        return None
    m = re.search(r"Причина:\s*```\s*(.*?)```", t, re.S)
    return (m.group(1) if m else t).strip()


NOT_FOUND_RX = re.compile(r"not found|missing|не найден|не объявлен", re.I)


def missing(t):
    r = fail_reason(t)
    return r is not None and bool(NOT_FOUND_RX.search(r))


HIT_RX = re.compile(r"^### `([^`]+)` \(строка (\d+)[^)]*\)\s*$", re.M)


def hits(t):
    """search_code exact/regex/smart -> [{key, path, line, snippet: [str], match: str}]"""
    out = []
    ms = list(HIT_RX.finditer(t or ""))
    for i, m in enumerate(ms):
        block = t[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(t)]
        pm = re.search(r"Файл в выгрузке `([^`]+)`", block)
        snip = []
        if "```bsl\n" in block:
            body = block[block.index("```bsl\n") + 7:]
            body = body[: body.rindex("```")] if "```" in body else body
            snip = body.rstrip("\n").split("\n")
        line = int(m.group(2))
        k = min(2, line - 1)                       # the snippet starts two lines above the hit
        out.append({"key": m.group(1), "path": pm.group(1) if pm else m.group(1), "line": line, "snippet": snip,
                    "match": snip[k] if k < len(snip) else ""})
    return out


def total(t):
    m = re.search(r"(?:строк|модулей) с совпадениями: (\d+)", t or "")
    return int(m.group(1)) if m else None


OFFSET_RX = re.compile(r"Повторите тот же поиск с offset=(\d+)")
MAX_PAGES = 10                  # 10 x 500 lines; one page of exact/regex takes 10-20 s on this configuration


# a refusal of the `path` parameter as such, and a refusal of the path given in it
NO_PARAM_RX = re.compile(r"неизвестн\w* (?:параметр|аргумент|поле)|(?:unknown|unexpected) (?:parameter|argument|field|property)|additional propert", re.I)
PATH_RX = re.compile(r"\bpath\b|\bпут[ьия]\b", re.I)


def no_path(t):
    """the reply says that there is no such file or folder in the dump (or that it is not a module)"""
    r = fail_reason(t)
    return r is not None and (missing(t) or bool(PATH_RX.search(r))) and not NO_PARAM_RX.search(r)


def search_paged(call, args, pages=MAX_PAGES, complete_only=False):
    """search_code exact/regex/all_of with the offset the reply asks for -> one text: the first page with the hits of all
    pages after it. complete_only: stop after the first page when the rest would not fit in `pages` pages (a count
    that needs the whole list is not worth a partial one)."""
    ok, t, _ = call("search_code", args)
    t = t or ""
    if "path" in args and NO_PARAM_RX.search(fail_reason(t) or ""):  # a path filter this server does not take: without it
        args = {k: x for k, x in args.items() if k != "path"}
        ok, t, _ = call("search_code", args)
        t = t or ""
    if fail_reason(t):
        return t
    cut = lambda s: s.split("\n> Показано", 1)[0]
    parts, n = [cut(t)], total(t)
    if complete_only and n is not None and n > pages * args.get("limit", LIMIT):
        return t
    last, off = t, 0
    for _ in range(pages - 1):
        m = OFFSET_RX.search(last)
        if not m or int(m.group(1)) <= off:
            break
        off = int(m.group(1))
        ok, last, _ = call("search_code", {**args, "offset": off})
        last = last or ""
        if fail_reason(last):
            break
        i = last.find("\n### `")
        parts.append(cut(last[i:]) if i >= 0 else "")
    return "\n".join(parts)


def PG(args_fn, norm, **kw):
    """a search_code variant that follows the paging: same args and norm as a plain one"""
    return {"tool": "search_code", "run": lambda call, v, ctx: norm(search_paged(call, args_fn(v, ctx), **kw), None, v, ctx)}


TRUNC_FILE = Path(__file__).parent / "runs" / "trunc-feenlace.jsonl"
TRUNC_FILE.parent.mkdir(exist_ok=True)     # appended, never cleared here: delete it before a run


def note_trunc(t, v):
    """search_code has no cursor: a reply that shows fewer hits than it counts is cut by limit; keep the fact"""
    n, shown = total(t), len(hits(t))
    if n is not None and n > shown and "модулей" not in (t or "")[:300]:
        with TRUNC_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"vars": v, "total": n, "shown": shown}, ensure_ascii=False) + "\n")


def proc_from_snippet(h):
    """procedure header at or above the hit line inside the snippet (the snippet is all mc gives)"""
    k = min(2, h["line"] - 1)
    for s in reversed(h["snippet"][: k + 1]):
        m = HEADER_RX.match(s)
        if m:
            return m.group(1)
        if re.match(r"^\s*(?:EndProcedure|EndFunction|КонецПроцедуры|КонецФункции)\b", s, re.I):
            return None
    return None


def in_comment(line, rx):
    """every match of rx in the line sits after // (strings are not parsed: rare in practice)"""
    code = line.split("//")[0]
    return not rx.search(code)


def dump_path(v, ctx, p):
    """a path of the question -> the path under --dump: the main dump is the root, the extension lies in cfe/<Name>/"""
    return f"cfe/{lay.ext_name(ctx)}/{p}" if lay.ext_name(ctx) and lay.is_ext(v) else p


def ru_kind(k):
    return KIND_RU.get(k) or w.ru_kind(k) or k


def kn(s):
    """'Справочник.X' / 'cfg:CatalogRef.X' / 'Catalog.X' -> 'Catalog.X'"""
    s = re.sub(r"^(?:cfg|xs|v8|d\d+p\d+):", "", str(s).strip())
    k, _, n = s.partition(".")
    return f"{REF_KINDS.get(k, ru_kind(k))}.{n}" if n else REF_KINDS.get(k, ru_kind(k))


def strip_type(s):
    return re.sub(r"^(?:cfg|xs|v8|d\d+p\d+):", "", str(s).strip())


def split_obj(full):
    k, _, n = str(full).partition(".")
    return ru_kind(k), n


def md_origin(d, ctx):
    """metadata_summary and find_event_subscriptions name the files they read in "sources"; the first one is the object's"""
    for s in d.get("sources") or []:
        if isinstance(s, dict) and s.get("path"):
            return lay.origin(s["path"], ctx)
    return None


# ---------------------------------------------------------------- metadata_summary

def ms_args(kind, name, **kw):
    return {"kind": "object", "object_type": kind, "name": name, **kw}


NOT_COUNTED = re.compile(r"Выгрузки расширений не учтены[^\n\"]*")


def gap(t):
    """why the reply is incomplete by its own word: "complete": false or the warning about extensions it did not read"""
    d = md_json(t) or {}
    if d.get("complete") is False:
        ws = [x if isinstance(x, str) else str(x.get("message") or x.get("code") or "") for x in d.get("warnings") or []]
        own = [x for x in ws if not NOT_COUNTED.search(x)]
        if own or not ws:
            return ": ".join(["complete=false", *own[:1]])
    m = NOT_COUNTED.search(t or "")
    return m.group(0) if m else None


def absent(t):
    """no such object; the refusal too may say that extensions were not read"""
    return {"not_found": True, **({"partial": gap(t)} if gap(t) else {})}


def ms_norm(pick):
    def norm(t, st, v, ctx):
        if missing(t):
            return absent(t)
        d = md_json(t)
        if d is None:
            return None
        return w.with_partial(lay.told(pick(d, v), md_origin(d, ctx), ctx), gap(t))
    return norm


def prop(d, name):
    for p in d.get("properties") or []:
        if p.get("name") == name:
            return p.get("value")
    return None


def members(d, v):
    out = [x["name"] for x in d.get("attributes") or []]
    for sec in ("table_parts", "dimensions", "resources"):
        out += [x["name"] for x in d.get(sec) or []]
    return out


def attr_type(d, v):
    want = v["attribute"].lower()
    for sec in ("attributes", "dimensions", "resources"):
        for x in d.get(sec) or []:
            if x.get("name", "").lower() == want:
                return [strip_type(t) for t in x.get("types") or []]
    # the object lists all its attributes, dimensions and resources and the asked one is not there: the same answer
    # regsorm (o22_norm) counts as "no such attribute"; mc has no explicit flag, the list is the evidence
    return {"not_found": True}


def data_refs_out(d, v):
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for k, y in x.items():
                if k not in ("properties", "predefined", "reference_lists", "sources", "selection", "warnings"):
                    walk(y)
        elif isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, str):
            m = re.fullmatch(r"(?:cfg:|d\d+p\d+:)?(\w+)\.([\wА-Яа-яЁё]+)", x)
            if m and (m.group(1) in REF_KINDS or m.group(1) == "DefinedType"):
                found.add(f"{REF_KINDS.get(m.group(1), m.group(1))}.{m.group(2)}")
    walk(d)
    found.discard(v["object"])
    return sorted(found)


def module_flags(d, v):
    out = [f for f in ("Global", "ClientManagedApplication", "Server", "ExternalConnection", "ClientOrdinaryApplication",
                       "ServerCall", "Privileged") if prop(d, f) == "true"]
    r = prop(d, "ReturnValuesReuse")
    if r and r != "DontUse":
        out.append(f"ReturnValuesReuse={r}")
    return out


def run_predefined(call, v, ctx):
    kind, name = split_obj(v["object"])
    out, off = [], 0
    while True:
        ok, t, st = call("metadata_summary", ms_args(kind, name, predefined_offset=off, predefined_limit=500))
        if missing(t):
            return absent(t)
        d = md_json(t)
        if d is None:
            return None
        p = d.get("predefined") or {}

        def walk(items):
            for it in items or []:
                out.append(it["name"])
                walk(it.get("children") or it.get("items"))
        walk(p.get("items"))
        tot = p.get("total") or 0
        off += 500
        if off >= tot:
            return w.with_partial(lay.told(out, md_origin(d, ctx), ctx), gap(t))


def run_exchange_content(call, v, ctx):
    """Ext/Content.xml of the plan, 500 items a page. status missing = the plan has no such file: it is there, its content is empty"""
    out, off = [], 0
    while True:
        t = call("metadata_summary", ms_args("ExchangePlan", v["plan"], exchange_content_offset=off, exchange_content_limit=500))[1]
        if missing(t):
            return absent(t)
        d = md_json(t) or {}
        p = d.get("exchange_content") or {}
        if p.get("status") not in ("ok", "missing"):         # unavailable, invalid, unsupported: the content is not known
            return None
        out += [kn(x["metadata"]) for x in p.get("items") or []]
        off += 500
        if off >= (p.get("total") or 0):
            return w.with_partial(lay.told(out, md_origin(d, ctx), ctx), gap(t))


def http_methods(d, v):
    return [f"{t['template']} {m['http_method']} {m['handler']}" for t in d.get("url_templates") or [] for m in t.get("methods") or []]


def ws_operations(d, v):
    return [f"{o['name']}:{o['procedure']}" for o in d.get("operations") or []]


def job_method(d, v):
    m = prop(d, "MethodName") or ""
    return [re.sub(r"^CommonModule\.", "", m)] if m else []


def subsystem_args(v, ctx):
    """a path goes as 'Подсистема.A.B' (the form mc itself suggests when a short name is ambiguous)"""
    return {"kind": "subsystem", "name": "Подсистема." + v["subsystem"].replace("/", ".")}


def subsystem_content(d, v):
    return [kn(x) for x in d.get("content") or []]


# ---------------------------------------------------------------- other dump tools

def run_containing(call, v, ctx):
    """analyze_subsystems names a subsystem and its root, not the path between them: a nested one is asked by its name.
    An empty list says whether the object is there; when it says "not checked" one more call looks at the object"""
    ok, t, _ = call("analyze_subsystems", {"action": "containing", "object": v["object"]})
    if fail_reason(t):
        return absent(t) if missing(t) else None
    out = []
    for name, root in re.findall(r"^- (\S+) \(корень: ([^)]+)\)", t or "", re.M):
        out += [name] if name == root else subsystem_paths(call, name, root, v["object"])
    if not out and "Объект найден в конфигурации" not in (t or ""):
        card = call("metadata_summary", ms_args(*split_obj(v["object"])))[1]
        if missing(card):
            return absent(card)
    return w.with_partial(lay.pack(out, None, ctx), gap(t))


def subsystem_paths(call, name, root, obj):
    """['A/B/C'] from the file the summary was read from. An ambiguous name is refused with the full names of its namesakes: the only
    one under the root is the answer, of several those that hold the object (the list has one line for all of them). When no
    reply gives the path the name stays alone, the levels are not guessed"""
    for q in (name, f"Подсистема.{root}.{name}"):
        t = call("metadata_summary", {"kind": "subsystem", "name": q})[1]
        same = [x.split(".") for x in re.findall(r"Подсистема\.([\w.]+)", fail_reason(t) or "")]
        same = [x for x in same if (x[0], x[-1]) == (root, name)]
        if len(same) > 1:
            same = [x for x in same if obj in subsystem_content(
                md_json(call("metadata_summary", {"kind": "subsystem", "name": "Подсистема." + ".".join(x)})[1]) or {}, None)]
        if same:
            return ["/".join(x) for x in same]
        for s in (md_json(t) or {}).get("sources") or []:
            p = re.findall(r"Subsystems/([^/]+?)(?=/|\.xml$)", s.get("path") or "")
            if p and (p[0], p[-1]) == (root, name):
                return ["/".join(p)]
    return [name]


def norm_subs(t, st, v, ctx):
    if missing(t):
        return absent(t)
    d = md_json(t)
    if d is None:
        return None
    return w.with_partial(lay.told([s["name"] for s in d.get("subscriptions") or [] if not v.get("event") or s.get("event") == v["event"]],
                                   md_origin(d, ctx), ctx), gap(t))


def form_args(v, ctx):
    kind, name = split_obj(v["object"])
    a = {"object_type": kind, "object_name": name}
    if v.get("form"):
        a["form_name"] = v["form"]
    return a


def sections(t):
    """markdown -> {heading: text}"""
    out, cur = {}, None
    for line in (t or "").split("\n"):
        m = re.match(r"^(#{2,3}) (.+)$", line)
        if m:
            cur = m.group(2).strip(); out[cur] = []
        elif cur:
            out[cur].append(line)
    return {k: "\n".join(x) for k, x in out.items()}


def form_failed(t):
    """-> (failed, answer). The failure is headed "Структура формы не получена" and has the reason of the dump: "..., причина `not_found`"
    after the refusal of 1C, "Причина `not_found`" for the kinds read from the dump only (CommonForm)"""
    if missing(t) or "Структура формы не получена" in (t or "") and re.search(r"причина `not_found`", t, re.I):
        return True, {"not_found": True}
    return bool(fail_reason(t)) or "Структура формы не получена" in (t or ""), None


def norm_form_handlers(t, st, v, ctx):
    failed, ans = form_failed(t)
    if failed:
        return ans
    s = sections(t)
    out = set()
    for h in ("Обработчики событий", "События элементов"):      # "Команды формы" = command actions, not counted
        out |= set(re.findall(r"→ ([\wА-Яа-яЁё]+)\(", s.get(h, "")))
    return lay.pack(sorted(out), None, ctx)


def norm_form_attrs(t, st, v, ctx):
    failed, ans = form_failed(t)
    if failed:
        return ans
    s = sections(t)
    if "Реквизиты формы" in s:                      # 1.30: the list itself; the columns of a table are a cell of its row
        rows = [x.strip("|").split("|")[0].strip() for x in s["Реквизиты формы"].split("\n") if x.startswith("|")]
        return lay.pack(rows[2:], None, ctx)
    out = set()
    for line in s.get("Элементы формы", "").split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[3] and cells[3] != "Путь к данным" and not set(cells[3]) <= set("-"):
            out.add(cells[3].split(".")[0])
    for line in s.get("Динамические списки формы", "").split("\n"):
        m = re.match(r"^\| `([^`]+)` \|", line)
        if m:
            out.add(m.group(1))
    return lay.pack(sorted(out), None, ctx)


# ---------------------------------------------------------------- search_code

def sc(query, mode, **kw):
    return {"query": query, "mode": mode, "limit": LIMIT, **kw}


def file_lines(t, ctx, keep=None):
    return lay.files([[h["path"], h["line"]] for h in hits(t) if keep is None or keep(h)], ctx)


def norm_lines(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    return file_lines(t, ctx)


def norm_scoped(t, st, v, ctx):
    if fail_reason(t):
        return {"not_found": True} if no_path(t) else None
    note_trunc(t, v)
    pref = v["scope_glob"].rstrip("*")
    if not pref.endswith("/"):
        return file_lines(t, ctx, lambda h: lay.same_file(h["path"], pref, v, ctx))
    return file_lines(t, ctx, lambda h: lay.rel(h["path"], ctx).startswith(pref))


def scope_args(v, ctx):
    kind, _ = split_obj(v["scope_object"])
    g = v["scope_glob"]
    return sc(v["pattern"], "exact", category=kind,       # path takes a file or a folder of the dump
              path=dump_path(v, ctx, g.split("*")[0]))


def run_scoped(call, v, ctx):
    """path takes one file or folder, so a scope that covers both parts is asked twice"""
    got = []
    for o in lay.scope_origins(v, ctx):
        p = {**v, "origin": "ext"} if o == "ext" else v
        got.append((norm_scoped(search_paged(call, scope_args(p, ctx)), None, p, ctx), None))
    return got[0][0] if len(got) == 1 else lay.merge(got, ctx)


def norm_in_proc(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    out = set()
    for h in hits(t):
        p = proc_from_snippet(h)
        if p:
            out.add((h["path"], p))
    return lay.files(sorted(out), ctx)


ALLOF_RX = re.compile(r"^- `[^`]+`, `([^`]+)`, строки \d+.\d+ \(`([^`]+)`\)\. Найдено (\d+) из (\d+)", re.M)


def norm_all_of(t, st, v, ctx):
    if fail_reason(t):
        return None
    m1, m2 = re.search(r"совпадений[^:]*: (\d+)", t), re.search(r"Показано методов: (\d+)", t)
    if m1 and m2 and int(m1.group(1)) > int(m2.group(1)):
        with TRUNC_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"vars": v, "total": int(m1.group(1)), "shown": int(m2.group(1))}, ensure_ascii=False) + "\n")
    # with no full match mc lists the nearest methods ("Найдено 1 из 2. Не хватает: ..."): only full matches count
    return lay.files([[p, m] for m, p, a, b in ALLOF_RX.findall(t) if a == b], ctx)


def allof_trick_args(v, ctx):
    p = v["pattern"]
    return {"terms": [p, p[:-1]], "mode": "all_of", "limit": LIMIT}


def run_in_proc_union(call, v, ctx):
    """all_of keeps a hit only inside the method body (the header line is not searched), the exact hits whose line is
    a method header name that method: the union answers "in which procedure" without reading code"""
    ok1, t1, _ = call("search_code", allof_trick_args(v, ctx))
    t2 = search_paged(call, sc(v["pattern"], "exact"))
    if fail_reason(t1) or fail_reason(t2):
        return None
    note_trunc(t2, v)
    norm_all_of(t1, None, v, ctx)                    # keeps the note about a cut reply
    out = {(p, m) for m, p, a, b in ALLOF_RX.findall(t1 or "") if a == b}
    for h in hits(t2):
        m = HEADER_RX.match(h["match"])
        if m:
            out.add((h["path"], m.group(1)))
    return lay.files(sorted(out), ctx)


def norm_count(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    n = total(t)
    if n is None:
        return {"lines": 0, "files": 0} if "ничего не найдено" in t.lower() else None
    hs = hits(t)
    a = {"lines": n}
    if len(hs) >= n:                                # not truncated: files can be counted from the hits
        a["files"] = len({h["path"] for h in hs})
    return a


def norm_smart_procs(t, st, v, ctx):
    if fail_reason(t):
        return None
    out = []
    for h in hits(t):
        p = proc_from_snippet(h)
        if p:
            out.append([h["path"], p])
    return lay.files(out, ctx)


def norm_smart_semantic(t, st, v, ctx):
    if fail_reason(t):
        return None
    return lay.files([[h["path"], proc_from_snippet(h) or ""] for h in hits(t)][:10], ctx)


def unicode_bounds(rx):
    r"""\b of RE2 knows ASCII letters only: at the ends of the regex it becomes a boundary for Cyrillic names too (hits are lines,
    so the character it takes does not matter)"""
    rx = re.sub(r"^((?:\(\?i\))?)\\b", lambda m: m.group(1) + f"(?:^|{NB})", rx)
    rx = re.sub(r"(?<!\\)\\b$", lambda m: f"(?:{NB}|$)", rx)
    return re.sub(r"(?<!\\)((?:\\\\)*)\\w", lambda m: m.group(1) + r"[\pL\d_]", rx) if "[" not in rx.replace(NB, "") else rx


def words_header_args(v, ctx):
    ws = [re.escape(x) for x in v["words"]]
    alts = ["".join(r"[\pL\d_]*" + x for x in perm) + r"[\pL\d_]*" for perm in itertools.permutations(ws)]
    rx = r"(?i)^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+(?:" + "|".join(alts) + r")\s*\("
    return sc(rx, "regex")


def camel(name):
    return {x.lower() for x in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[А-ЯЁ]?[а-яё]+", name)} | w.camel_ru(name)


def norm_header_words(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    out = []
    for h in hits(t):
        m = HEADER_RX.match(h["match"])
        if m and {x.lower() for x in v["words"]} <= camel(m.group(1)):    # the regex matches substrings: keep whole words
            out.append([h["path"], m.group(1)])
    return lay.files(out, ctx)


def norm_files(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    return lay.files(sorted({h["path"] for h in hits(t)}), ctx)


def def_args(v, ctx):
    return sc(r"(?i)^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+" + re.escape(v["name"]) + r"\s*\(",
              "regex")


def region_args(v, ctx):
    return sc(r"(?i)^\s*#(?:Region|Область)\s+" + re.escape(v["region"]) + "(?:" + NB + "|$)", "regex")


def ref_prefixes(kind):
    """the words before '.Name' that may mean the kind, as sent to mc"""
    ru, many = RU_OF.get(kind, kind), RU_MANAGER.get(kind)
    p = f"(?:{kind}|{ru})" + r"[\pL]*"
    # the Russian plural may change the stem: РегистрСведений -> РегистрыСведений
    return p if not many or many.startswith(ru) else f"(?:{p}|{many})"


def ref_words(kind):
    """the same for the lines of the reply (Python): of the Russian words only the platform's own, ДокументПродажи.X is a variable"""
    ru, many = RU_OF.get(kind), RU_MANAGER.get(kind)
    return f"(?:{kind}[A-Za-zА-Яа-яЁё]*" + (f"|{ru}(?:{RU_SUFFIX})?" if ru else "") + (f"|{many}" if many else "") + ")"


def or_missing(run):
    """nothing found in the text: only then one more call tells a missing object from an unused one"""
    def fn(call, v, ctx):
        ans = run(call, v, ctx)
        look = [call] + ([ctx["call_ext"]] if ctx.get("call_ext") else [])      # an object of the extension is known to its server
        if w.unwrap(ans)[0] == [] and all(missing(c("metadata_summary", ms_args(*split_obj(v["object"])))[1]) for c in look):
            return {"not_found": True}
        return ans
    return fn


def refs_args(v, ctx):
    kind, name = split_obj(v.get("object_ru") if v.get("spelling") == "ru" else v["object"])
    return sc(f"(?i)(?:^|{NB}){ref_prefixes(kind)}\\s*(?:\\.\\s*{re.escape(name)}(?:{NB}|$)|\\[\\s*\"{re.escape(name)}\"\\s*\\])", "regex")


def norm_refs(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    kind, name = split_obj(v["object"])
    rx = re.compile(rf"(?<![\wА-Яа-яЁё]){ref_words(kind)}\s*(?:\.\s*{re.escape(name)}(?![\wА-Яа-яЁё])|\[\s*\"{re.escape(name)}\"\s*\])", re.I)
    return lay.files(sorted({h["path"] for h in hits(t) if not in_comment(h["match"], rx)}), ctx)      # rx not found at all = in_comment


def refq_args(v, ctx):
    kind, name = split_obj(v["object"])
    return sc(f"(?i)(?:^|[^\\pL\\d_.])(?:{kind}|{RU_OF.get(kind, kind)})\\s*\\.\\s*{re.escape(name)}(?:{NB}|$)", "regex")


# ИЗ, ГДЕ, ССЫЛКА count in capitals only: in lower case they are plain words of a message ("Ошибка из ...")
QWORD_RX = re.compile(r"(?<![\wА-Яа-яЁё])(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ|WHERE|REFS)|ИЗ|ГДЕ|ССЫЛКА)(?![\wА-Яа-яЁё])")


def query_line(s):
    """a line of a query text: a '|' continuation line, or a quoted line with a query word"""
    s = s.split("//")[0]
    return bool(re.match(r"^\s*\|", s)) or ('"' in s and bool(QWORD_RX.search(s)))


def norm_refq(t, st, v, ctx):
    if fail_reason(t):
        return None
    note_trunc(t, v)
    kind, name = split_obj(v["object"])
    rx = re.compile(rf"(?<![\wА-Яа-яЁё.])(?:{kind}|{RU_OF.get(kind, kind)})\s*\.\s*{re.escape(name)}(?![\wА-Яа-яЁё])", re.I)
    return lay.files(sorted({h["path"] for h in hits(t) if query_line(h["match"]) and not in_comment(h["match"], rx)}), ctx)


MODULE_OF = {"ObjectModule.bsl": "ObjectModule", "ManagerModule.bsl": "ManagerModule", "RecordSetModule.bsl": "RecordSetModule",
             "CommandModule.bsl": "CommandModule", "ValueManagerModule.bsl": "ValueManagerModule"}
QKINDS_ALL = QUERY_KINDS + [RU_OF[k] for k in QUERY_KINDS] + ["РегистрРасчета", "ПланВидовРасчета", "Последовательность",
                                                               "КритерийОтбора", "ВнешнийИсточникДанных"]
QTABLE_RX = re.compile(r"(?<![\wА-Яа-яЁё.])(" + "|".join(sorted(set(QKINDS_ALL), key=len, reverse=True)) + r")\.([\wА-Яа-яЁё]+)", re.I)


def mq_args(v, ctx):
    p = v["path"].split("/")
    a = {"category": p[0]}
    if p[-1] == "Module.bsl":
        a["module"] = "МодульФормы" if "Forms" in p or p[0] == "CommonForms" else "Модуль"
    elif p[-1] in MODULE_OF:
        a["module"] = MODULE_OF[p[-1]]
    kinds = "|".join(sorted(set(QKINDS_ALL), key=len, reverse=True))
    # c2de900: the path filter takes the module file of the dump (the string after "Файл в выгрузке"); without it the
    # category+module filter still returns thousands of lines of other objects and the 500 cut falls before ours
    return sc(r"(?i)(?:^\s*\||\").*(?:^|[^\pL\d_.])(?:" + kinds + r")\.[\pL\d_]+", "regex", path=dump_path(v, ctx, v["path"]), **a)


def norm_mq(t, st, v, ctx):
    if fail_reason(t):
        return {"not_found": True} if no_path(t) else None
    note_trunc(t, v)
    out = {}                                         # table -> the part of the file that reads it
    canon = {k.lower(): k for k in QUERY_KINDS}
    for h in hits(t):
        if not lay.same_file(h["path"], v["path"], v, ctx) or not query_line(h["match"]):
            continue
        for m in QTABLE_RX.finditer(h["match"].split("//")[0]):
            k = canon.get(m.group(1).lower()) or w.ru_kind(m.group(1)) or m.group(1)
            out[f"{k}.{m.group(2)}"] = lay.origin(h["path"], ctx)
    return lay.pack(sorted(out), [out[k] for k in sorted(out)], ctx)


def norm_pair(t, st, v, ctx):
    if re.search(r"не найдена в подборке", t or ""):
        return {"not_found": True}
    return t if t else None


# ---------------------------------------------------------------- the table

def O(norm_pick):
    return ms_norm(norm_pick)


ADAPTERS = {
    "O1.1": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: {"kind": "configuration"},
              "norm": O(lambda d, v: (d.get("object_counts") or {}).get(v["kind"], 0))}],
    "O1.3": [{"mode": "0", "tool": "metadata_summary", "args": subsystem_args, "norm": O(subsystem_content),
              "note": "name = 'Подсистема.A.B' (a bare short name is refused when ambiguous)"}],
    "O1.4": [{"mode": "0", "run": run_containing,
              "note": "analyze_subsystems gives the subsystem and its root; the path of a nested one by metadata_summary kind=subsystem; an empty list the server has not checked: metadata_summary of the object"}],
    "O2.1": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(v["kind"], v["name"]), "norm": O(members)}],
    "O2.2": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(*split_obj(v["object"])), "norm": O(attr_type)}],
    "O2.4": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("Enum", v["name"]),
              "norm": O(lambda d, v: [x["name"] for x in d.get("values") or []])}],
    "O2.5": [{"mode": "0", "run": run_predefined, "note": "predefined_limit=500, paged by predefined_offset"}],
    "O2.6": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(*split_obj(v["object"])),
              "norm": O(lambda d, v: d.get("forms") or [])}],
    "O2.7": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(*split_obj(v["object"])),
              "norm": O(lambda d, v: [prop(d, v["property"])] if prop(d, v["property"]) is not None else [])}],
    "O2.8": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("DefinedType", v["name"]),
              "norm": O(lambda d, v: [strip_type(x) for x in d.get("types") or []])}],
    "O2.9": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("Document", v["document"]),
              "norm": O(lambda d, v: (d.get("reference_lists") or {}).get("BasedOn") or [])}],
    "O3.1": [{"mode": "0", **PG(lambda v, c: sc(v["pattern"], "exact"), norm_lines)}],
    "O3.2": [{"mode": "0", **PG(lambda v, c: sc(v["regex"], "regex"), norm_lines)},
             {"mode": "0", **PG(lambda v, c: sc(unicode_bounds(v["regex"]), "regex"), norm_lines),
              "note": "\\b at the ends written as a Unicode boundary, and \\w as Unicode classes, as the tool description advises (RE2 \\b and \\w are ASCII only)"}],
    "O3.3": [{"mode": "F", "tool": "search_code", "run": run_scoped,
              "note": "category = kind of scope_object, path = the file or the folder of the scope; paged by offset; the scope is filtered from the reply again"}],
    "O3.4": [{"mode": "0", **PG(lambda v, c: sc(v["pattern"], "exact"), norm_in_proc),
              "note": "procedure only when its header is inside the 5-line snippet"},
             {"mode": "0", "run": run_in_proc_union,
              "note": "2 calls: all_of [pattern, pattern minus last char] (body hits) + exact (hits on a method header line)"}],
    "O3.5": [{"mode": "0", "tool": "search_code", "args": lambda v, c: {"terms": v["terms"], "mode": "all_of", "limit": LIMIT},
              "norm": norm_all_of}],
    "O3.6": [{"mode": "0", **PG(lambda v, c: sc(v["pattern"], "exact"), norm_count, complete_only=True),
              "note": "lines from the header; files from the hits when all pages fit in 10 pages of 500 lines (else the first page only)"}],
    "O4.1": [{"mode": "0", "tool": "search_code", "args": lambda v, c: {"query": " ".join(v["words"]), "mode": "smart", "limit": 50},
              "norm": norm_smart_procs, "note": "smart: text search, procedure only from the snippet"},
             {"mode": "0", **PG(words_header_args, norm_header_words),
              "note": "regex over method headers: every order of the words inside the name"}],
    "O4.3": [{"mode": "0", **PG(region_args, norm_files)}],
    "O4.4": [{"mode": "0", "tool": "search_code", "args": lambda v, c: {"query": v["query"], "mode": "smart", "limit": 10},
              "norm": norm_smart_semantic}],
    "O5.1": [{"mode": "0", **PG(def_args, norm_files),
              "note": "no definition tool: regex over method headers"}],
    "O5.3": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("CommonModule", v["module"]), "norm": O(module_flags)}],
    "O8.1": [{"mode": "0", "run": or_missing(PG(refs_args, norm_refs)["run"]),
              "note": "regex: kind words (EN/RU, managers, Ref, Object...) + '.' + name; matches inside // dropped; nothing found: metadata_summary"}],
    "O8.2": [{"mode": "F", "run": or_missing(PG(refq_args, norm_refq)["run"]),
              "note": "regex 'Kind.Name' (EN/RU); kept lines that look like query text (| or a quote), comments dropped; nothing found: metadata_summary"}],
    "O8.4": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(*split_obj(v["object"])), "norm": O(data_refs_out),
              "note": "Ref and DefinedType types of attributes, table parts, dimensions, resources"}],
    "O9.1": [{"mode": "F", "tool": "find_event_subscriptions",
              "args": lambda v, c: {"name": split_obj(v["object"])[1], "object_type": split_obj(v["object"])[0]},
              "norm": norm_subs, "note": "object_type given; event narrowing done on the reply"}],
    "O10.1": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("Document", v["document"]),
               "norm": O(lambda d, v: (d.get("reference_lists") or {}).get("RegisterRecords") or [])}],
    "O11.1": [{"mode": "0", "tool": "get_form_structure", "args": form_args, "norm": norm_form_handlers}],
    "O11.2": [{"mode": "0", "tool": "get_form_structure", "args": form_args, "norm": norm_form_attrs,
               "note": "section 'Реквизиты формы' (1.30); without it the first segments of element data paths + dynamic list attributes"}],
    "O12.1": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args(*split_obj(v["owner"])),
               "norm": O(lambda d, v: d.get("templates") or [])}],
    "O14.1": [{"mode": "F", **PG(mq_args, norm_mq),
               "note": "regex Kind.Name on query-looking lines, path = the module file, category+module of the path, paged by offset; the module filtered from the reply again"}],
    "O15.1": [{"mode": "0", "tool": "bsl_syntax_help", "args": lambda v, c: {"query": v["query"]}, "norm": norm_pair}],
    "O19.1": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("HTTPService", v["service"]),
               "norm": O(http_methods), "note": "url_templates (1.30)"}],
    "O19.2": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("WebService", v["service"]),
               "norm": O(ws_operations), "note": "operations (1.30)"}],
    "O19.3": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("ScheduledJob", v["job"]), "norm": O(job_method)}],
    "O19.5": [{"mode": "0", "run": run_exchange_content, "note": "exchange_content (1.30), exchange_content_limit=500, paged by exchange_content_offset"}],
    "O19.7": [{"mode": "0", "tool": "metadata_summary", "args": lambda v, c: ms_args("XDTOPackage", v["package"]),
               "norm": O(lambda d, v: [prop(d, "Namespace")] if prop(d, "Namespace") is not None else [])}],
}

# ---------------------------------------------------------------- two servers

# The metadata tools read the root of --dump alone and advise to give the folder of the extension to a server of its own.
# probe.py starts it with --ext and passes it as ctx["call_ext"]; the variants marked "needs": "call_ext" run only then.
# search_code of the first server already covers both parts and is never asked of the second one.

def plain(ctx):
    """each server answers for its own dump alone: the source is known by the server, not by the path"""
    return {k: x for k, x in ctx.items() if k != "ext_name"}


def ask_one(var, call, v, ctx, gaps):
    """the answer of one server without its mark; the mark goes to gaps. That the extension was not read is no gap here: the other
    server reads it"""
    if "run" in var:
        a = var["run"](call, v, plain(ctx))
    else:
        ok, t, st = call(var["tool"], var["args"](v, plain(ctx)))
        a = var["norm"](t, st, v, plain(ctx))
    if not isinstance(a, dict) or "partial" not in a:
        return a
    gaps += [] if NOT_COUNTED.search(a["partial"]) else [a["partial"]]
    a = {k: x for k, x in a.items() if k != "partial"}
    return a["items"] if set(a) == {"items"} else a


def join(parts, ctx, gaps):
    """a part that could not be read makes the whole answer unreadable: half of it must not pass for the whole"""
    return None if any(a is None for a, _ in parts) else w.with_partial(lay.merge(parts, ctx), gaps[0] if gaps else None)


def nothing(a):
    return a == [] or isinstance(a, dict) and bool(a.get("not_found"))


def both(op, first=False):
    """the first variant of op asked of both servers. An adopted object is one object: what both have is main's, the extension
    adds the rest. first: one value of one object, the extension is asked only when the main configuration has none"""
    var = ADAPTERS[op][0]

    def run(call, v, ctx):
        parts, gaps = [], []
        for o in lay.scope_origins(v, ctx):                   # one part when the question names it
            if first and parts and not nothing(parts[0][0]):
                break
            parts.append((ask_one(var, call if o == "main" else ctx["call_ext"], v, ctx, gaps), o))
        return join(parts, ctx, gaps)
    return {"mode": var["mode"], "needs": "call_ext", "run": run,
            "note": "two servers: " + ("the extension only when main has no answer" if first else "both, merged with the source")}


def is_missing(a):
    return isinstance(a, dict) and bool(a.get("not_found"))


def object_of(call, kind, ctx):
    """some object of the kind in the main configuration: no tool lists them, so its name is taken from the path of a module, or
    from the objects outside the subsystems"""
    t = call("search_code", sc(r"(?i)^\s*(?:Procedure|Function|Процедура|Функция)\s", "regex", category=kind, limit=50))[1]
    for h in hits(t):
        p = lay.rel(h["path"], ctx).split("/")
        if lay.origin(h["path"], ctx) == "main" and w.DIR_KIND.get(p[0]) == kind:
            return p[1]
    t = call("analyze_subsystems", {"action": "orphans"})[1]
    return next((x.partition(".")[2] for x in map(kn, re.findall(r"^- (\S+)\s*$", t or "", re.M)) if x.startswith(kind + ".")), None)


def whole_kind(call, v, ctx, gaps):
    """subscriptions of the main configuration to every object of the kind (CatalogObject): an object that only the extension has is
    under them too, but its name is unknown to the server of the main dump. The answer about any other object of the same kind
    tells them apart: the last type of "matches" is the set, not an object"""
    kind = split_obj(v["object"])[0]
    name = object_of(call, kind, ctx)
    t = name and call("find_event_subscriptions", {"name": name, "object_type": kind})[1]
    d = md_json(t) if t and not missing(t) else None
    if d is None:
        gaps.append(f"подписки основной конфигурации на весь вид {kind} не узнать: нет ответа ни об одном ее объекте этого вида")
        return []
    if gap(t) and not NOT_COUNTED.search(gap(t)):
        gaps.append(gap(t))
    return [s["name"] for s in d.get("subscriptions") or [] if (not v.get("event") or s.get("event") == v["event"])
            and any(m.get("path") and "." not in m["path"][-1] for m in s.get("matches") or [])]


def subs_with_kind(call, v, ctx):
    parts, gaps = [], []
    for o in lay.scope_origins(v, ctx):
        parts.append((ask_one(ADAPTERS["O9.1"][0], call if o == "main" else ctx["call_ext"], v, ctx, gaps), o))
    if len(parts) == 2 and is_missing(parts[0][0]) and parts[1][0] is not None and not is_missing(parts[1][0]):
        parts[0] = (whole_kind(call, v, ctx, gaps), "main")
    return join(parts, ctx, gaps)


def both_forms(op):
    """get_form_structure of the first server opens a form of the extension too and does not say so: whether main has the form is
    asked of its metadata, and only when the extension has it"""
    var = ADAPTERS[op][0]

    def in_main(call, v):
        t = call("metadata_summary", ms_args(*split_obj(v["object"])))[1]
        return not missing(t) and (not v.get("form") or v["form"].casefold() in {x.casefold() for x in (md_json(t) or {}).get("forms") or []})

    def run(call, v, ctx):
        at, parts, gaps = lay.scope_origins(v, ctx), [], []
        if "ext" in at:
            parts.append((ask_one(var, ctx["call_ext"], v, ctx, gaps), "ext"))
        if "main" in at and (not parts or nothing(parts[0][0]) and parts[0][0] != [] or in_main(call, v)):
            parts.insert(0, (ask_one(var, call, v, ctx, gaps), "main"))
        return join(parts, ctx, gaps)
    return {"mode": var["mode"], "needs": "call_ext", "run": run,
            "note": "two servers: the extension, then main if its metadata has the form; merged with the source"}


def run_count_both(call, v, ctx):
    """objects of a kind in both parts, an adopted one counted once. The extension's server gives a number without names; the names are
    those outside its subsystems and those of its modules, and they are used only when there are as many of them as it counts"""
    kind, ext, at = v["kind"], ctx["call_ext"], lay.scope_origins(v, ctx)

    def count(c):
        d = md_json(c("metadata_summary", {"kind": "configuration"})[1])
        return None if d is None else (d.get("object_counts") or {}).get(kind, 0)
    n = count(call) if "main" in at else 0
    m = count(ext) if "ext" in at else 0
    if not m or n is None:
        return None if m is None else n
    t = ext("analyze_subsystems", {"action": "orphans"})[1]
    names = {x.partition(".")[2] for x in map(kn, re.findall(r"^- (\S+)\s*$", t or "", re.M)) if x.startswith(kind + ".")}
    if len(names) < m:
        t = search_paged(ext, sc(r"(?i)^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s", "regex", category=kind))
        for h in hits(t):
            p = h["path"].split("/")
            if w.DIR_KIND.get(p[0]) == kind:
                names.add(p[1])
    if len(names) != m:
        return None                                          # some objects stay without a name: own or adopted is not known
    own = 0
    for x in sorted(names):
        d = md_json(ext("metadata_summary", ms_args(kind, x))[1])
        if d is None:
            return None
        own += prop(d, "ObjectBelonging") != "Adopted"
    return n + own


for _op in ("O1.3", "O1.4", "O2.1", "O2.2", "O2.4", "O2.5", "O2.6", "O2.8", "O2.9", "O8.4", "O9.1", "O10.1", "O12.1", "O19.1", "O19.2", "O19.5"):
    ADAPTERS[_op].append(both(_op))
for _op in ("O2.7", "O5.3", "O19.3", "O19.7"):
    ADAPTERS[_op].append(both(_op, first=True))
ADAPTERS["O9.1"].append({"mode": "F", "needs": "call_ext", "run": subs_with_kind,
                         "note": "two servers; an object of the extension alone: and the subscriptions of main to its whole kind, by the answer about another object of the kind"})
for _op in ("O11.1", "O11.2"):
    ADAPTERS[_op].append(both_forms(_op))
ADAPTERS["O1.1"].append({"mode": "0", "needs": "call_ext", "run": run_count_both,
                         "note": "two servers: main + own objects of the extension; adopted ones told by ObjectBelonging of each"})
