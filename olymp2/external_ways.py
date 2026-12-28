"""Способы, которых адаптеры не знают, хотя инструмент у MCP есть, и правки условий, одинаковые для всех.

    extend(server, A, W, L, names, put, X)    вызывает external.install; put(объект, имя, значение) запоминает старое значение
Каждый способ - ещё один вариант операции в A.ADAPTERS, прежние остаются. Чем он сделан, сказано в note.
Правила одни на всех: строка запроса - query_line, таблицы - TABLE_RX, разбор XML - x_*, метода нет в модуле - «такого нет».
"""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

HEAD_RX = re.compile(r"^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+(\w+)\s*\(", re.I)
END_RX = re.compile(r"^\s*(?:EndProcedure|EndFunction|КонецПроцедуры|КонецФункции)\b", re.I)
QWORD_RX = re.compile(r"(?<!\w)(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ|WHERE)|ИЗ|ГДЕ)(?!\w)")
KINDS = ("ChartOfCharacteristicTypes|InformationRegister|AccumulationRegister|AccountingRegister|DocumentJournal|ChartOfAccounts|"
         "BusinessProcess|ExchangePlan|Catalog|Document|Constant|Enum|Task|ПланВидовХарактеристик|РегистрСведений|РегистрНакопления|"
         "РегистрБухгалтерии|ЖурналДокументов|ПланСчетов|БизнесПроцесс|ПланОбмена|Справочник|Документ|Константа|Перечисление|Задача")
TABLE_RX = re.compile(r"(?<![\w.])(" + KINDS + r")\.(\w+)", re.I)
# заголовки и концы методов одним регулярным выражением RE2
METHODS_RE2 = (r"(?i)^\s*(?:(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+[\pL\d_]+\s*\(|"
               r"EndProcedure|EndFunction|КонецПроцедуры|КонецФункции)")


def query_line(s):
    """строка текста запроса: продолжение с «|» или строка с кавычкой и словом запроса"""
    s = s.split("//")[0]
    return s.lstrip().startswith("|") or '"' in s and bool(QWORD_RX.search(s))


def tables(W, lines):
    return sorted({W.kind_name(m.group(1) + "." + m.group(2)) for s in lines for m in TABLE_RX.finditer(s.split("//")[0])})


def inside_method(ms, line):
    """имя метода, в котором строка; "" вне методов. ms: [[имя, первая строка, последняя]]"""
    return next((n for n, a, b in ms if a <= line <= (b or a)), "")


# ---------------------------------------------------------------- вызовы из текста метода: одинаково у всех, кто не даёт графа

CALL_RX = re.compile(r"(?<![\w.])(?:(\w+)\s*\.\s*)?(\w+)\s*\(")
FACTORY_RX = re.compile(r"(\w+)\s*=\s*(?:\w+\.)?(?:ОбщийМодуль|CommonModule)\(\s*\"(\w+)\"\s*\)", re.I)


def calls_of(lines, own, known):
    """строки метода -> [имя | Модуль.Имя]. own - методы модуля, known(модуль, метод) - есть ли такой метод общего модуля в ответах MCP"""
    var, out = {}, set()
    for s in lines:
        for m in FACTORY_RX.finditer(s.split("//")[0]):
            var[m.group(1).casefold()] = m.group(2)
    own = {n.casefold(): n for n in own}
    for s in lines:
        s = re.sub(r'"[^"]*(?:"|$)', '""', s).split("//")[0]
        if s.lstrip().startswith("|") or HEAD_RX.match(s):
            continue
        for mod, name in CALL_RX.findall(s):
            if not mod:
                out |= {own[name.casefold()]} if name.casefold() in own else set()
            else:
                mod = var.get(mod.casefold(), mod)
                if f"{mod}.{name}" not in out and known(mod, name):
                    out.add(f"{mod}.{name}")
    return sorted(out)


def by_steps(callees, v):
    """вызовы по шагам, до четырёх. callees(путь, метод) -> [имя | Модуль.Имя] | None, если метода нет"""
    goal, front, seen = f"{v['to_module']}.{v['to']}".casefold(), [(v["from_path"], v["from"])], set()
    for depth in range(1, 5):
        nxt = []
        for path, method in front:
            got = callees(path, method)
            if got is None and depth == 1:
                return {"not_found": True}
            for x in got or []:
                if x.casefold() == goal:
                    return {"reachable": True, "len": depth}
                m, _, name = x.rpartition(".")
                to = (path, name) if not m else (f"CommonModules/{m}/Ext/Module.bsl", name)
                if "." not in m and to not in seen:
                    seen.add(to)
                    nxt.append(to)
        front = nxt
    return {"reachable": False, "len": None}


def is_call(v):
    """fn(строка, сам ли это модуль метода): вызов Модуль.Метод( где угодно, голое Метод( - только в самом модуле"""
    q = re.escape(v["method"])
    qual = re.compile(r"(?<![\w.])(?:Module|Модуль)?" + re.escape(v["module"]) + r"\s*\.\s*" + q + r"\s*\(", re.I)
    bare = re.compile(r"(?<![\w.])" + q + r"\s*\(", re.I)

    def fn(line, home):
        line = line.split("//")[0]
        return not HEAD_RX.match(line) and bool(qual.search(line) or home and bare.search(line))
    return fn


def add_calls(A, put, tool, of_method, ops=("O7.2", "O7.4")):
    """of_method(call, ctx, путь, метод) -> [имя | Модуль.Имя] | None"""
    def callees(call, v, ctx):
        got = of_method(call, ctx, v["path"], v["method"])
        return {"not_found": True} if got is None else got
    note = "вызовы из текста метода, разбор на клиенте; графа вызовов MCP здесь не даёт"
    if "O7.2" in ops:
        add(A, put, "O7.2", callees, tool, note)
    if "O7.4" in ops:
        add(A, put, "O7.4", lambda call, v, ctx: by_steps(lambda p, m: of_method(call, ctx, p, m), v), tool, note)


def cut(ms, method):
    """[[имя, первая, последняя]] -> (первая, последняя) метода или None"""
    return next(((a, b) for n, a, b in ms or [] if n.casefold() == method.casefold()), None)


# ---------------------------------------------------------------- XML внешнего объекта

def tag(e):
    return e.tag.rsplit("}", 1)[-1]


def kids(e, name):
    return [c for c in (e if e is not None else ()) if tag(c) == name]


def kid(e, *path):
    for name in path:
        e = next(iter(kids(e, name)), None)
    return e


def name_of(e):
    return kid(e, "Properties", "Name").text


def x_members(root, v, W):
    return [name_of(e) for e in kid(root[0], "ChildObjects") if tag(e) in ("Attribute", "TabularSection")]


def x_type(root, v, W):
    for e in kids(kid(root[0], "ChildObjects"), "Attribute"):
        if name_of(e).casefold() == v["attribute"].casefold():
            return sorted(re.sub(r"^\w+:", "", t.text) for t in kid(e, "Properties", "Type") if tag(t) in ("Type", "TypeSet"))
    return {"not_found": True}


def x_handlers(root, v, W):
    return sorted({e.text for e in root.iter() if tag(e) == "Event"})          # команды формы лежат в Action, а не в Event


def x_form_attrs(root, v, W):
    return [e.get("name") for e in kids(kid(root, "Attributes"), "Attribute")]


def x_params(root, v, W):
    return sorted(kid(e, "name").text for e in kids(root, "parameter"))


def x_reads(root, v, W):
    return tables(W, [s for e in root.iter() if tag(e) == "query" for s in (e.text or "").splitlines()])


def f_object(v, n):
    return n + ".xml"


def f_form(v, n):
    return f"{n}/Forms/{v['form']}/Ext/Form.xml"


def f_schema(v, n):
    return f"{n}/Templates/{v['template']}/Ext/Template.xml"


BY_XML = {"O2.1": (f_object, x_members), "O2.2": (f_object, x_type), "O11.1": (f_form, x_handlers), "O11.2": (f_form, x_form_attrs),
          "O12.2": (f_schema, x_params), "O12.3": (f_schema, x_reads)}


# ---------------------------------------------------------------- общее

def add(A, put, op, run, tool, note):
    put(A.ADAPTERS, op, [*A.ADAPTERS.get(op, []), {"mode": "F", "tool": tool, "run": run, "note": note}])


def wrap(A, put, op, around):
    put(A.ADAPTERS, op, [{**x, "run": around(x["run"])} for x in A.ADAPTERS[op]])


def add_xml(A, W, X, names, put, ops, read):
    """read(call, ctx, путь эталона) -> текст файла или None. Разбор на клиенте - как read_xml_variant у code-index-mcp в стенде"""
    def variant(where, parse):
        def run(call, v, ctx):
            n = v["name"] if "name" in v else X.owner(v.get("object") or v.get("owner"), names)
            text = read(call, ctx, where(v, n))
            return {"not_found": True} if text is None else parse(ET.fromstring(text.encode("utf-8")), v, W)
        return run
    for op in ops:
        add(A, put, op, variant(*BY_XML[op]), "read_file", "XML внешнего объекта через read_file, разбор на клиенте")


def full_kind(X, kind):
    """DataProcessor -> ExternalDataProcessor"""
    return next((k for k, plain in X.PLAIN.items() if plain == kind), kind)


# ---------------------------------------------------------------- по серверам

def rlm(A, W, L, names, put, X):
    def ask(call, ctx, body):
        kind, val = A.rx(call, ctx, body)
        if kind == "err":
            raise A.RlmError(val)
        return val

    def text(call, ctx, path):
        """read_file нумерует строки: «  1 | текст»"""
        return ask(call, ctx, "if not " + A.there(path) + ":\n    return None\n"
                              "return re.sub(r'(?m)^ *\\d+ \\| ?', '', read_file(" + repr(path) + "))")

    def methods(call, ctx, path):
        return ask(call, ctx, "if not " + A.there(path) + ":\n    return None\n"
                              "return [[p['name'], p['line'], p['end_line']] for p in extract_procedures(" + repr(path) + ")]")

    add_xml(A, W, X, names, put, ("O12.2", "O12.3"), lambda call, ctx, p: text(call, ctx, X.place("rlm", p, names).removeprefix("cf/")))

    def line_context(call, v, ctx):
        ms = methods(call, ctx, v["path"])
        return {"not_found": True} if ms is None else [inside_method(ms, v["line"])]
    add(A, put, "O6.4", line_context, "rlm_execute", "extract_procedures: границы методов модуля")

    def in_procs(call, v, ctx):
        """методы, в строках которых есть подстрока: у остальных номер строки или имя метода есть прямо в ответе поиска"""
        return L.files(ask(call, ctx, "hits, out = {}, set()\n"
                           "for x in safe_grep(" + repr(A.lit(v["pattern"])) + ", max_files=" + str(A.BIG) + ")['results']:\n"
                           "    hits.setdefault(x['file'], []).append(x['line'])\n"
                           "for f, ls in hits.items():\n"
                           "    for p in extract_procedures(f):\n"
                           "        if any(p['line'] <= n <= (p['end_line'] or p['line']) for n in ls):\n"
                           "            out.add((f, p['name']))\n"
                           "return sorted(map(list, out))"), ctx)
    add(A, put, "O3.4", in_procs, "rlm_execute", "safe_grep по тексту, метод - по границам extract_procedures")

    def queries(call, v, ctx):
        s = text(call, ctx, v["path"])
        return {"not_found": True} if s is None else tables(W, filter(query_line, s.splitlines()))
    add(A, put, "O14.1", queries, "rlm_execute", "read_file модуля, строки запросов - на клиенте")

    def xml_by_dirs(call, v, ctx):
        """count_matches по всем XML сразу не успевает: у rlm_execute предел 300 с (больше схема не даёт), и файлов берётся не больше
        60000. Та же функция по папкам верхнего уровня: мелкие вместе, до 15000 файлов на вызов, иначе кончатся 25 вызовов сеанса"""
        n = ask(call, ctx, "import collections\nreturn dict(collections.Counter(f.replace('\\\\', '/').split('/')[0] for f in glob_files('**/*.xml')))")
        parts, size = [], 0
        for top in sorted(n):
            if not parts or size + n[top] > 15000:
                parts, size = [*parts, []], 0
            parts[-1].append(top)
            size += n[top]
        files, cut = [], []
        for part in parts:
            for r in ask(call, ctx, f"return [count_matches({v['pattern']!r}, file_types='xml', path=p, group_by='file', top={A.BIG}) for p in {part!r}]"):
                files += [x["file"] for x in r["top"]]
                if r["truncated"] or r["failed_files"] or r["files_matched"] != len(r["top"]):
                    cut.append(f"{part}: truncated {r['truncated']}, failed_files {r['failed_files']}")
        return W.with_partial(L.files(sorted(f for f in set(files) if not f.endswith("ConfigDumpInfo.xml")), ctx), "; ".join(cut))
    add(A, put, "O3.7", xml_by_dirs, "rlm_execute", "count_matches(path=папка верхнего уровня), мелкие папки одним вызовом")

    def of_method(call, ctx, path, method):
        ms = methods(call, ctx, path)
        at = cut(ms, method)
        if not at:
            return None
        lines = text(call, ctx, path).splitlines()[at[0] - 1:at[1]]
        return calls_of(lines, [m[0] for m in ms], lambda m, n: bool(cut(methods(call, ctx, f"CommonModules/{m}/Ext/Module.bsl"), n)))
    add_calls(A, put, "rlm_execute", of_method, ("O7.2",))

    def checked(run):
        """пусто: есть ли сам метод? Та же проверка отсутствия, что у остальных"""
        def fn(call, v, ctx):
            ans = run(call, v, ctx)
            if W.unwrap(ans)[0] == []:
                ms = methods(call, ctx, f"CommonModules/{v['module']}/Ext/Module.bsl") or []
                if v["method"].casefold() not in {m[0].casefold() for m in ms}:
                    return {"not_found": True}
            return ans
        return fn
    wrap(A, put, "O7.1", checked)


def regsorm(A, W, L, names, put, X):
    top = X.PLACE["regsorm"]

    def told(run):
        """found:false «Определение функции с таким именем отсутствует» - явное «такого нет»; у get_callees стенд это уже понимает"""
        def fn(call, v, ctx):
            gone = []

            def seen(tool, args):
                r = call(tool, args)
                if tool == "get_callers" and A.J(r[1]).get("found") is False:
                    gone.append(tool)
                return r
            ans = run(seen, v, ctx)
            return {"not_found": True} if gone and W.unwrap(ans)[0] == [] else ans
        return fn
    wrap(A, put, "O7.1", told)

    def queries(run):
        """без конфигурации в индексе нет ни одного объекта, и сверять имена таблиц не с чем"""
        def fn(call, v, ctx):
            seen = []

            def keep(tool, args):
                r = call(tool, args)
                seen.append((tool, r[1]))
                return r
            ans = run(keep, v, ctx)
            if W.unwrap(ans)[0] == [] and A.R(call("bsl_sql", {"sql": "SELECT count(*) FROM metadata_objects"})[1]).get("rows") in ([[0]], [[1]]):     # 1 - сама обработка, если она лежит внутри
                files = [f for tool, t in seen if tool == "grep_code" for f in (A.R(t).get("files") or {}).values()]
                return tables(W, [str(s).split(":", 1)[-1] for rows in files for s in rows])
            return ans
        return fn
    wrap(A, put, "O14.1", queries)

    def callers(call, v, ctx):
        """вызов по тексту, как у mcp-1c и unica: переменной модуля хватает имени МодульX"""
        own, call_in = f"CommonModules/{v['module']}/Ext/Module.bsl", is_call(v)
        r = A.R(call("grep_code", {"regex": r"(?i)(?:^|[^\w])" + re.escape(v["method"]) + r"\s*\(", "path_glob": "**/*.bsl", "limit": A.BIG})[1])
        if "files" not in r:
            return None
        out = set()
        for f, lines in r["files"].items():
            for x in lines:
                n, _, code = str(x).partition(":")
                if call_in(code, L.rel(f, ctx) == own):
                    q = {"path": f, "line": int(n)}
                    names_ = W.unwrap(A.o64_norm(call("get_line_context", q)[1], None, q, ctx))[0]
                    out.add((f, names_[0] if names_ else ""))
        if not out and A.J(call("get_callers", {"function_name": v["method"]})[1]).get("found") is False:
            return {"not_found": True}
        return W.with_partial(L.files(sorted(out), ctx), "truncated: true" if r.get("truncated") else None)
    add(A, put, "O7.1", callers, "grep_code", "вызов по тексту; вызывающий метод - get_line_context")

    def by_prefix(call, v, ctx):
        """вид внешнего объекта виден только в его корневом XML"""
        kind = full_kind(X, v["kind"])
        out = set()
        for tool in ("grep_code", "grep_text"):
            t = call(tool, {"pattern": f"<{kind} uuid=", "path_glob": top[kind] + "/*.xml", "limit": A.BIG})[1]
            for f, _ in A.grep_hits(t):
                name = f.removeprefix(top[kind] + "/").removesuffix(".xml")
                if "/" not in name and name.casefold().startswith(v["prefix"].casefold()):
                    out.add(name)
        return sorted(out)
    add(A, put, "O1.2", by_prefix, "grep_code", "корневые XML внешних объектов")
    add_xml(A, W, X, names, put, BY_XML, lambda call, ctx, p: A.read_whole(call, X.place("regsorm", p, names))[0])


def feenlace(A, W, L, names, put, X):
    """чтения файла нет, но search_code (regex, path) отдаёт заголовки и концы методов с номерами строк"""
    def search(call, rx, **kw):
        t = A.search_paged(call, A.sc(rx, "regex", **kw))
        why = A.fail_reason(t)
        if why and A.no_path(t):
            return None
        if why:
            raise RuntimeError(why)
        return A.hits(t)

    def outline(call, path):
        """[[имя, первая строка, последняя]] или None, если файла нет"""
        hs = search(call, METHODS_RE2, path=path)
        if hs is None:
            return None
        out = []
        for h in sorted(hs, key=lambda h: h["line"]):
            m = HEAD_RX.match(h["match"])
            if m:
                out.append([m.group(1), h["line"], None])
            elif END_RX.match(h["match"]) and out and out[-1][2] is None:
                out[-1][2] = h["line"]
        return out

    def of_module(pick):
        def run(call, v, ctx):
            ms = outline(call, v["path"])
            return {"not_found": True} if ms is None else pick(ms, v)
        return run

    def body(ms, v):
        got = [m for m in ms if m[0].casefold() == v["method"].casefold()]
        return {"start": got[0][1], "end": got[0][2]} if got else {"not_found": True}
    note = "regex по заголовкам и концам методов файла"
    add(A, put, "O6.1", of_module(body), "search_code", note)
    add(A, put, "O6.2", of_module(lambda ms, v: sorted({m[0] for m in ms})), "search_code", note)
    add(A, put, "O6.4", of_module(lambda ms, v: [inside_method(ms, v["line"])]), "search_code", note)

    def of_method(call, ctx, path, method):
        ms = outline(call, path)
        at = cut(ms, method)
        if not at:
            return None
        lines = [h["match"] for h in search(call, r"[\pL\d_]\s*\(", path=path) or [] if at[0] <= h["line"] <= at[1]]
        return calls_of(lines, [m[0] for m in ms], lambda m, n: bool(cut(outline(call, f"CommonModules/{m}/Ext/Module.bsl"), n)))
    add_calls(A, put, "search_code", of_method)

    def by_prefix(call, v, ctx):
        top = X.PLACE["feenlace"][full_kind(X, v["kind"])]
        rx = re.compile("(?:^|/)" + re.escape(top) + "/([^/]+)/")
        ends = r"(?i)^\s*(?:EndProcedure|EndFunction|КонецПроцедуры|КонецФункции)"      # по строке на метод: страниц вдвое меньше
        got = {m.group(1) for h in search(call, ends, path=top + "/", module="МодульОбъекта") or [] for m in [rx.search(h["path"])] if m}
        return sorted(n for n in got if n.casefold().startswith(v["prefix"].casefold()))
    add(A, put, "O1.2", by_prefix, "search_code", "папки объектов, у которых в модуле объекта есть методы: модуля менеджера у внешних объектов нет")

    def callers(call, v, ctx):
        """вызов по тексту, как у unica: Модуль.Метод где угодно, голое имя - только в самом модуле"""
        own, call_in = f"CommonModules/{v['module']}/Ext/Module.bsl", is_call(v)
        at = {}
        for h in search(call, "(?i)(?:^|" + A.NB + ")" + re.escape(v["method"]) + r"\s*\(") or []:
            if call_in(h["match"], L.rel(h["path"], ctx) == own):
                at.setdefault(h["path"], []).append(h["line"])
        out = set()
        for path, lines in at.items():
            ms = outline(call, path) or []
            out |= {(path, inside_method(ms, x)) for x in lines}
        if not out and v["method"].casefold() not in {m[0].casefold() for m in outline(call, own) or []}:
            return {"not_found": True}
        return L.files(sorted(out), ctx)
    add(A, put, "O7.1", callers, "search_code", "вызов по тексту; вызывающий метод - по заголовкам файла")


def unica(A, W, L, names, put, X):
    def in_queries(call, v, c):
        """Вид.Имя в строках запросов по всему коду, как у mcp-1c"""
        kind, name = v["object"].split(".", 1)
        ru = next((r for r, k in W.KIND_RU.items() if k == kind), kind)
        rx = "(?:" + kind + "|" + ru + r")\." + re.escape(name)
        ok, t, _ = call("unica.search", {"query": rx + r"\b", "regex": True, "ignoreCase": True, "limit": 50, "_maxpages": 400})
        if not A.pages_ok(t):
            return None
        whole = re.compile(r"(?<![\w.])" + rx + r"(?!\w)", re.I)
        got = {A.addr2path(m.get("at") or "") for m in A.matches(t)
               if query_line(m.get("snippet") or "") and whole.search(m["snippet"].split("//")[0])}
        return sorted(p for p in got if p)
    add(A, put, "O8.2", in_queries, "unica.search", "regex Вид.Имя по всему коду, строки запросов - на клиенте")

    def used_in(call, v, c):
        """те же выражения, что у mcp-1c в стенде: слово вида (менеджер, Ссылка, Объект...) + точка + имя, вне комментария"""
        import adapters_feenlace as F
        kind, name = v["object"].split(".", 1)
        tail = lambda end: rf"\s*(?:\.\s*{re.escape(name)}{end}|\[\s*\"{re.escape(name)}\"\s*\])"
        ok, t, _ = call("unica.search", {"query": f"(?i)(?:^|{F.NB})" + F.ref_prefixes(kind) + tail(f"(?:{F.NB}|$)"), "regex": True,
                                         "limit": 50, "_maxpages": 400})
        if not A.pages_ok(t):
            return None
        rx = re.compile(r"(?<!\w)" + F.ref_words(kind) + tail(r"(?!\w)"), re.I)
        got = {A.addr2path(m.get("at") or "") for m in A.matches(t) if rx.search((m.get("snippet") or "").split("//")[0])}
        return sorted(p for p in got if p)
    add(A, put, "O8.1", used_in, "unica.search", "regex по всему коду, как у mcp-1c: справочник ссылок (corpus=references) внешние наборы не читает")

    text = A.ADAPTERS["O7.1"][0]

    def callers(call, v, c):
        """поиск по тексту стенда; пусто - есть ли сам метод: проверка отсутствия, как у остальных"""
        _, t, st = call(text["tool"], text["args"](v, c))
        ans = text["norm"](t, st, v, c)
        if W.unwrap(ans)[0] == [] and A.not_found(call("unica.view", {"at": f"main:CommonModule.{v['module']}.Method.{v['method']}", "limit": 1})[1]):
            return {"not_found": True}
        return ans
    put(A.ADAPTERS, "O7.1", [{"mode": "0", "tool": text["tool"], "run": callers, "note": text["note"]}, *A.ADAPTERS["O7.1"][1:]])

    def refs_in(call, v, c):
        """к ответу справочника ссылок - внешние объекты, прочитанные по одному: типы их реквизитов"""
        out = set(A.data_refs_in(call, v, {**c, "_set": "main"}) or [])
        for kind, s in X.SETS.items():
            for i in A.items(call("unica.view", {"at": f"{s}:{kind}", "limit": 50, "_maxpages": 100})[1]):
                full = i["at"].split(":", 1)[1]
                if v["object"] in (A.data_refs_out(call, {"object": full}, {**c, "_set": s}) or []):
                    out.add(full)
        return sorted(out)
    if "unica" not in X.INSIDE:
        add(A, put, "O8.3", refs_in, "unica.view", "corpus=references и обход внешних объектов: типы реквизитов")

    def about(path):
        return {"path": path, "part": "ext" if X.owner(path, names) else "main"}

    def graph_steps(call, v, c):
        """ветка Callee по шагам, как у bsl-analyzer ветка вызывающих"""
        def step(path, method):
            got = A.callees(call, {**about(path), "method": method}, c)
            return got if isinstance(got, list) else None
        return by_steps(step, v)
    add(A, put, "O7.4", graph_steps, "unica.view", "ветка Callee по шагам, до четырёх")

    def of_method(call, ctx, path, method):
        mod, _ = A.module_addr(call, about(path), ctx)
        ok, t, _ = call("unica.view", {"at": f"{mod}.Method.{method}.Body"})
        if not A.pages_ok(t):
            return None
        own = A.outline(call, about(path), ctx)

        def known(m, n):
            return A.pages_ok(call("unica.view", {"at": f"main:CommonModule.{m}.Method.{n}", "limit": 1, "_single": True})[1])
        return calls_of(A.body_text(t).splitlines(), W.unwrap(own)[0], known)
    add_calls(A, put, "unica.view", of_method)

    paged = A._call_paged

    def not_forever(c, server, tool, args):
        """у внешних наборов графа вызовов нет вовсе («bsl-analyzer answered without a call graph»): стенд ждал бы его 15 минут"""
        if re.match(r"(?:epf|erf):.*\.Calle[re]", str(args.get("at"))):
            end = A.time.monotonic() + 60
            while A.time.monotonic() < end:
                r, t = A._await_task(c, c.call(tool, {k: x for k, x in args.items() if not k.startswith("_")}, timeout=60))
                if r.ok and "is not ready" not in t:
                    return paged(c, server, tool, args)
                A.time.sleep(5)
            raise RuntimeError("unica: call graph branch is not ready, callGraph: unavailable (минута ожидания)")
        return paged(c, server, tool, args)

    def again(c, server, tool, args, tries=4):
        """процесс unica сам перезапускается, и чтение обрывается: outcome_uncertain, а на следующей странице - invalid_cursor.
        В документации unica: чтение ничего не меняло, повтори вызов (skills/source-access/SKILL.md). Каждый повтор записан"""
        for n in range(1, tries + 1):
            try:
                r = not_forever(c, server, tool, args)
                why = "invalid_cursor" if '"code":"invalid_cursor"' in r[1].replace(" ", "") else None
            except RuntimeError as e:
                if "outcome_uncertain" not in str(e):
                    raise
                why = "outcome_uncertain"
            if not why:
                if "transport failure:" in r[1]:                 # стенд повторял 5 минут; без этого «не ответил» читается как «метода нет»
                    raise RuntimeError("unica: вызов не дошёл, " + r[1][r[1].index("transport failure:"):][:300])
                return r
            with open(X.RESTARTS, "a", encoding="utf-8") as f:
                f.write(json.dumps({"at": A.time.strftime("%Y-%m-%d %H:%M:%S"), "try": n, "why": why, "tool": tool, "args": args}, ensure_ascii=False) + "\n")
        raise RuntimeError(f"unica: {why} {tries} раза подряд")
    put(A, "_call_paged", again)


def bslan(A, W, L, names, put, X):
    def by_prefix(call, v, ctx):
        ids = tuple(f"mdo/{k}/" for k in {v["kind"], full_kind(X, v["kind"])})
        return sorted({c["display"] for c in A.resolve(call, v["prefix"])
                       if (c.get("id") or "").startswith(ids) and c["display"].casefold().startswith(v["prefix"].casefold())})
    add(A, put, "O1.2", by_prefix, "graph", "resolve по началу имени")

    def queries(call, v, ctx):
        node = A.first(lambda m: A.graph(call, "node", id="module/" + m), A.modules(v["path"], v, ctx))[1]["node"]
        items = A.graph(call, "source", ids=[m["id"] for m in node.get("methods") or []], max_output_tokens=A.ALL)["items"]
        return tables(W, [s for i in items for s in i["source"].splitlines() if query_line(s)])
    add(A, put, "O14.1", queries, "graph", "source методов модуля, строки запросов - на клиенте")

    def in_queries(call, v, ctx):
        """граф теряет таблицу, если соединение приклеено к запросу через «+»: к нему - методы, где поиск нашёл слово, проверка по тексту"""
        kind, name = v["object"].split(".", 1)
        got = set(W.unwrap(A.ADAPTERS["O8.2"][0]["run"](call, v, ctx))[0] or [])
        whole = f"{kind}.{name}".casefold()
        found = {A.hit_id(h, ctx): A.raw(h, ctx) for h in A.code_hits(call, name)}
        found.pop(None, None)
        for i, t in A.sources(call, list(found)).items():
            if whole in {x.casefold() for x in tables(W, filter(query_line, t.splitlines()))}:
                got.add(found[i])
        return L.files(sorted({W.rel_path(p) or p for p in got}), ctx)
    add(A, put, "O8.2", in_queries, "graph + search", "граф и методы, где search_code нашёл имя (не больше 50): строки запросов - на клиенте")

    def in_files(call, v, ctx):
        """search_code ищет целые слова: длинное имя, в котором строка только часть, он не видит. Методы файлов, которые он нашёл, прочитаны целиком"""
        out = {tuple(x) for x in W.unwrap(A.ADAPTERS["O3.4"][0]["run"](call, v, ctx))[0] or []}
        for path in sorted({W.rel_path(p) or p for p, _ in out}):
            node = A.first(lambda m: A.graph(call, "node", id="module/" + m), A.modules(path, v, ctx))[1]["node"]
            for i, t in A.sources(call, [m["id"] for m in node.get("methods") or []]).items():
                if v["pattern"].casefold() in t.casefold():
                    out.add((path, re.split(r"::|/", i)[-1]))
        return L.files(sorted({(W.rel_path(p) or p, n) for p, n in out}), ctx)
    add(A, put, "O3.4", in_files, "search + graph", "к найденным методам - остальные методы тех же файлов, текст проверен на клиенте")

    def refs_in(call, v, ctx):
        """карточка внешнего объекта называется ExternalDataProcessor, а стенд знает только виды конфигурации и такую ссылку отбрасывал"""
        out = set(W.unwrap(A.ADAPTERS["O8.3"][0]["run"](call, v, ctx))[0] or [])
        for f in A.references(call, v):
            path = X.canon(A.raw(f, ctx), names) or X.canon(f["path"], names) or ""
            n = path.removesuffix(".xml")
            if n in names:
                o = A.card(call, names[n], n)[1]
                if any(W.kind_name(x).casefold() == v["object"].casefold() for _, t in A.typed(o) for x in A.type_names(t)):
                    out.add(f"{names[n]}.{n}")
        return sorted(out)
    if "bslan" not in X.INSIDE:
        add(A, put, "O8.3", refs_in, "references + metadata", "как у стенда, но карточки внешних объектов тоже читаются")

    def both(call, v, ctx):
        """граф и references теряют разные файлы, оба ответа без пометки о неполноте: вместе"""
        parts = [x["run"](call, v, ctx) for x in A.ADAPTERS["O8.1"][:2]]
        return sorted({W.rel_path(p) or p for a in parts for p in W.unwrap(a)[0] or []})
    add(A, put, "O8.1", both, "graph + references", "граф и references вместе")


WAYS = {"rlm": rlm, "regsorm": regsorm, "feenlace": feenlace, "unica": unica, "bslan": bslan}


def extend(server, A, W, L, names, put, X):
    if server in WAYS:
        WAYS[server](A, W, L, names, put, X)
