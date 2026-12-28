"""Пометки о неполноте из сохранённых ответов (поле replies): одно правило для шести MCP.

    python olymp2/marks.py <папка записей> --questions questions.json [--conf conf.json] [--rules rules.json] [--out папка]
                                                  -> marks.json и сводка на экране

Читает файлы, где сохранён текст ответов (probe.py с ключом --replies): повтор r1-<имя>.json и основной прогон <имя>.json. Если основных
файлов несколько, их называет --conf, тот же, что у places.py. places.py берёт marks.json по ключу "marks" этого файла.

marks.json: {сервер: {id вопроса: {"режим/способ": "причина"}}}, только пометки, которые относятся к вопросу.
Таблица RULES решает судьбу каждой фразы. Правила идут по порядку, кусок текста забирает первое подошедшее:
    MARK   пометка о вопросе, попадает в marks.json
    SKIP   фраза не о вопросе или ответ дочитан, why говорит почему
    CONST  новая постоянная фраза, ещё не разобранная. Если она о спрошенном, её засчитывают: CONST меняют на MARK
Слово из списка раннера (MARK_WORDS), которое не забрало ни одно правило, печатается как НЕРАЗОБРАННОЕ и не засчитывается.
"""
import argparse, collections, json, re, sys, time
from pathlib import Path

import scoring as w

MARK, SKIP, CONST = "MARK", "SKIP", "CONST"
DUP = "повтор: причину адаптер уже положил в answer.partial, судим по ней"


def rule(kind, rx, why, ops=None, not_ops=(), tool=None, where="reply", last=False, final=False, check=None):
    """rx    что считается фразой
    ops / not_ops   операции, для которых правило действует / не действует
    tool  имя инструмента (целиком)
    where reply: текст ответа и сохранённые раннером куски; answer: answer.partial, туда причину кладёт адаптер
    last  фраза верна только в последнем ответе этого инструмента: предыдущие адаптер дочитал следующей страницей
    final страницы склеены в один текст: rx находит true и false (группа 1), верно последнее значение
    check дополнительное условие по найденному куску; не выполнено - правило не подошло"""
    return {"kind": kind, "rx": re.compile(rx, re.I | re.S), "why": why, "ops": ops, "not_ops": not_ops, "tool": tool, "where": where,
            "last": last, "final": final, "check": check}


more = lambda m: int(m.group("all")) > int(m.group("shown"))

# слово partial у bsl-analyzer одно на все причины: без разобранной причины в том же ответе оно неразобранное
NEUTRAL = re.compile(r'"status":\s*"partial"|Полнота(?: типов)?: partial')

RULES = {
    "regsorm": [
        # find_references, get_data_links: подсказка о составных полях
        rule(MARK, r"(?:Входящие ссылки могут быть )?неполными|collapsed_composites_in_repo\W+true",
             "«В репозитории есть поля с более чем 30 ссылочными целями. Входящие ссылки могут быть неполными»", ops=("O8.3",)),
        rule(SKIP, r"(?:Входящие ссылки могут быть )?неполными|collapsed_composites_in_repo\W+true",
             "о ссылках из полей составного типа, а спрошены состав подсистем, функциональных опций или модули", not_ops=("O8.3",)),
        # grep_code, grep_text
        rule(SKIP, r'проход по ней остановлен досрочно.*?НЕ ДО КОНЦА|[^{}]*"lower_bound_only":true[^{}]*\}?',
             "о другой категории файлов: её адаптер спрашивает вторым вызовом", tool="grep_text"),
        rule(SKIP, r'проход по (?:ней|нему) остановлен досрочно.*?НЕ ДО КОНЦА|остановлен досрочно \([^)]*\)[^{}]*НЕ ДО КОНЦА[^{}]*|"other_category":\{[^{}]*\}|[^{}]*"lower_bound_only":true[^{}]*\}?',
             "grep_code о файлах grep_text (1.26.0): спрошены модули либо grep_text уже спрошен первым вызовом", tool="grep_code"),
        rule(MARK, r'"search_usage":\{[^{}]*"stop_reason":"[^"]+"[^{}]*\}', "поиск остановлен досрочно (stop_reason)"),
        rule(MARK, r'"shown":\d+,"truncated":true', "выдача поиска обрезана", tool="grep_code|grep_text|grep_body"),
        rule(MARK, r'"result":\{"complete":false|"search_usage":\{"complete":false(?:[^{}]*"stop_reason":null[^{}]*\})?',
             "complete: false при stop_reason: null: 4 файла больше предела (oversize: 4) не просмотрены", tool="grep_code"),
        # пометки о шапках файлов
        rule(SKIP, r'распаковка: incomplete frame|"file_annotations_incomplete":\{"attempted":\d+,"checked":\d+,"complete":false|file_annotations_incomplete',
             "о шапке файла (производный он или нет), а не о списке находок"),
        # вызовы
        rule(MARK, r"Проверка строковых ссылок неполна", "проверка строковых ссылок неполна", ops=("O7.1", "O7.3", "O7.5"), tool="get_callers|get_call_tree"),
        rule(MARK, r'обход упёрся в эту границу|"walk_depth_exhausted":true', "обход упёрся в max_depth, «пути нет» отсюда не следует", ops=("O7.4",)),
        rule(MARK, r'"walk_(?:nodes_capped|stopped_by_time)":true', "обход пути остановлен пределом", ops=("O7.4",)),
        rule(MARK, r"Пути нет в пределах max_depth: увеличьте max_depth", "find_path_bsl: «Пути нет в пределах max_depth: увеличьте max_depth»", ops=("O7.4",)),
        rule(MARK, r'"depth_exhausted":true', "обход связей упёрся в max_depth", ops=("O8.5",)),
        rule(MARK, r'"defined_types_skipped":(?:true|[1-9]\d*|\[[^\]])', "путь через определяемые типы не искали", ops=("O8.5",)),
        rule(SKIP, r"показаны первые \d+", "о платформенных обработчиках с тем же именем, узлы вызовов даны все", ops=("O7.3",)),
        rule(SKIP, r'"candidates_truncated":true', "адаптер переспрашивает по файлам вызывающих", ops=("O7.5",)),
        # чтение и списки
        rule(SKIP, r'Содержимое усечено|"truncated":true', "обрезан остаток файла, а не спрошенный диапазон", ops=("O6.3",)),
        rule(SKIP, r"ТЕЛО УСЕЧЕНО до головы.*?Показаны первые \d+", "опущена середина тела, спрошены номера строк", ops=("O6.1",)),
        rule(SKIP, r'"(?:body_)?truncated":true', "опущены тела методов, спрошены номера строк", ops=("O6.1",)),
        rule(SKIP, r'"truncated":true', "список из 50 имён адаптер дочитывает из индекса через bsl_sql", ops=("O4.2",)),
        rule(SKIP, r'"complete":false,"count":\d+|"warnings":\["source_not_found', "объекта нет, это и есть ответ", ops=("O9.1",)),
        rule(SKIP, r'"procedures_truncated":true', "обрезан список процедур, спрошены регистры", ops=("O10.3",)),
        rule(MARK, r'"warnings":\["\w+\.[^"]*набор движений используется', "posting_map: «набор движений используется, но запись в него не распознана»", ops=("O10.3",)),
        rule(MARK, r'"writes":\{"complete":false', "posting_map: список записей неполон (writes.complete: false)", ops=("O10.3",)),
        rule(MARK, r"Показаны первые N вызываемых", "get_callees: «Показаны первые N вызываемых», вызываемых больше предела", ops=("O7.2",)),
        rule(MARK, r'"\w*truncated":true|"\w*has_more":true', "выдача обрезана, следующей страницы не было", last=True),
    ],
    "bslan": [
        rule(MARK, r"composition_content_unsupported: no parts of the union.*", "части объединения наборов не разобраны (composition_content_unsupported)", where="answer", ops=("O12.3",)),
        rule(MARK, r"exchange_plan_content_complete: false", "состав плана обмена прочитан не весь (exchange_plan_content_complete)", where="answer", ops=("O19.5",)),
        rule(MARK, r'metadata references are a lower bound: unresolved or unsupported consumers remain"\}\],"status":"partial"|total_is_lower_bound\W+true|'
                    r'"metadata_incomplete_reasons":\[[^\]]*\]?|"outcome":"partial"',
             "references: «metadata references are a lower bound: unresolved or unsupported consumers remain»", tool="references"),
        rule(SKIP, r"semantic skipped: not configured[^}]*\}\],\s*\"status\":\s*\"partial\"", "search_code: «semantic skipped: not configured (set EMBEDDING_URL)»", tool="search"),
        rule(SKIP, r'"code":\s*"property_unavailable",\s*"path":\s*"[^"]*/(?:use_mode|fill_value|schedule)"', "не прочитаны use_mode, fill_value или расписание, их не спрашивали"),
        rule(SKIP, r'"code":\s*"technical_name_unavailable"|: technical_name_unavailable', "не назван тип стандартного реквизита спрошены собственные", ops=("O8.3", "O8.4")),
        rule(SKIP, r'"code":\s*"technical_name_unavailable"', "не назван тип реквизита или параметра формы, спрошены имена и обработчики", ops=("O11.1", "O11.2")),
        rule(MARK, r'"code":\s*"result_cap"', "references: «more references than limit» (result_cap)", tool="references"),
        rule(MARK, r'"code":\s*"property_unavailable",\s*"path":\s*"[^"]*exchange_plan_content"', "состав плана обмена не прочитан (property_unavailable)", ops=("O19.5",)),
        rule(MARK, r'"code":\s*"rights_unavailable"', "права роли не прочитаны (rights_unavailable)", ops=("O13.1", "O13.2")),
        rule(SKIP, r'"code":\s*"form_parameters_unread"', "не прочитаны параметры формы, спрошены обработчики или реквизиты", ops=("O11.1", "O11.2")),
        rule(SKIP, r'"code":\s*"composition_content_unsupported",[^\]]*"paths":\s*\["[^"\]]*totalField"\]|schema\}totalField"\]', "не разобраны итоговые поля схемы, спрошены таблицы или параметры", ops=("O12.2", "O12.3")),
        rule(SKIP, r'"code":\s*"composition_content_unsupported"|"path"s?:?\s*[^\]]*schema\}\w+"\]', "не разобраны оформление, итоги и связи наборов, спрошены таблицы или параметры; нет частей объединения - ответ и так ошибка", ops=("O12.2", "O12.3")),
        rule(SKIP, r'"(?:inherited_parameters_unread|inherited_attributes_unread|page_order_unread|nested_data_paths_unread|legacy_freshness_mtime_only)"',
             "параметры, страницы и пути к данным не спрошены (HARMLESS адаптера)", ops=("O11.1", "O11.2")),
        rule(MARK, r'"incomplete_reasons":\s*\[\s*"[^\]]*\]', "форма прочитана не вся", ops=("O11.1", "O11.2")),
        rule(MARK, r"усечён под max_output_tokens", "ответ усечён под max_output_tokens"),
        rule(MARK, r'"(?:truncated|budget_exhausted|histogram_truncated)":\s*true', "ответ обрезан", last=True),
        rule(SKIP, NEUTRAL.pattern, None),                               # само слово: причину говорит code рядом, см. NEUTRAL
    ],
    "feenlace": [
        rule(MARK, r"Выгрузки расширений не учтены.*", "metadata_summary, find_event_subscriptions: «Выгрузки расширений не учтены»", where="answer"),
        rule(MARK, r".+", "сервер сам назвал результат неполным", where="answer"),
        rule(SKIP, r'(?:неполны\. Причины: )?Выгрузки расширений не учтены|результат неполный|"complete":\s*false|"warnings?":\s*\[\s*[{"]',
             "судим по answer.partial: там адаптер учёл, что расширение прочитал второй сервер"),
        rule(MARK, r"Подборка неполная, отсутствие записи не означает отсутствие функции", "«Подборка неполная, отсутствие записи не означает отсутствие функции в платформе»", ops=("O15.1",)),
        rule(MARK, r"Просмотрены не все подкаталоги, поэтому расширения могли остаться незамеченными", "search_code: «Просмотрены не все подкаталоги, поэтому расширения могли остаться незамеченными»"),
        rule(SKIP, r"Запрос к HTTP-сервису 1С завершился ошибкой[^\n]*?неполные|HTTP-сервис[^\n]*?неполн\w+", "о живой базе 1С: форма прочитана из выгрузки", ops=("O11.1", "O11.2")),
        rule(SKIP, r"Показано[^\n]*", "спрошено число строк, оно в заголовке полное", ops=("O3.6",)),
        rule(SKIP, r"Показано[^\n]*", "спрошены первые десять", ops=("O4.4",)),
        rule(MARK, r"Показано[^\n]*Повторите тот же поиск с offset=\d+", "показаны не все строки, следующая страница не прочитана", last=True),
        rule(MARK, r"Показано (?P<shown>\d+) из (?P<all>\d+) модул\w+", "показаны не все модули", check=more),
        rule(MARK, r"совпадений[^:\n]*: (?P<all>\d+)\.? *Показано методов: (?P<shown>\d+)", "показаны не все методы", check=more),
    ],
    "rlm": [
        rule(MARK, r".+", "rlm сам назвал ответ неполным", where="answer"),
        rule(SKIP, r'\\*"signatures\\*":.*', "описание функции, а не ответ"),
        rule(SKIP, r"\w+, partial\b|\bpartial, \w+", "описание функции, а не ответ"),
        rule(SKIP, r'(?<![\w"\\])(?:has_more|fallback_reason|skipped_live|candidates|truncated|\w*partial\w*)\??(?=\s*[,}|])', "описание функции, а не ответ: имя поля без кавычек"),
        rule(SKIP, r'\\*"_meta\\*":\s*\{[^{}]*\\*"partial\\*":\s*true', "partial в _meta о другом"),
        rule(SKIP, r'\\*"(?:partial|\w*truncated|has_more|\w*budget_exceeded)\\*":\s*true', "адаптер прочитал поле: дочитал список либо положил причину в answer.partial"),
    ],
    "unica": [
        rule(MARK, r".+", "unica сама назвала ответ неполным", where="answer"),
        rule(MARK, r"relations\.basedOn is absent; the relation list may be incomplete", "связь basedOn не прочитана", ops=("O2.9",)),
        rule(MARK, r"relations\.registerRecords? is absent; the relation list may be incomplete", "связь registerRecords не прочитана", ops=("O10.1",)),
        rule(MARK, r"relations\.content is absent; the relation list may be incomplete", "связь content не прочитана", ops=("O1.3", "O19.5")),
        rule(SKIP, r"(?:relations\.\w+ is absent; )?the relation list may be incomplete|may be incomplete|relations\.\w+ не прочитано", "о связях другого вида"),
        rule(MARK, r'"(?:scanComplete|sourceCoverage"\s*:\s*\{"complete)"\s*:\s*(true|false)', "поиск не дошёл до конца (scanComplete: false на последней странице)",
             final=True, not_ops=("O4.4", "O15.1")),
        rule(SKIP, r'"complete":\s*false,\s*"scanComplete":\s*false', "то же поле рядом со scanComplete, судим по последней странице"),
        rule(SKIP, r'"detailsTruncated":\s*true', "о подробностях покрытия, а не о находках"),
        rule(SKIP, r'limitReached|"searchComplete":\s*false', "метод найден, дальше искать незачем; ненайденный адаптер отдаёт пустым", ops=("O6.1",)),
        rule(SKIP, r'limitReached|"searchComplete":\s*false', DUP, ops=("O5.1",)),
        rule(SKIP, r"symbol search returned incomplete results", DUP, ops=("O5.1", "O6.1")),
        rule(SKIP, r"result_too_large.*?read the module by regions and methods", "отказ отдать модуль целиком: адаптер прочитал строки следующим вызовом", ops=("O6.3",)),
    ],
    "edt": [
        rule(MARK, r".+", "EDT сам назвал ответ неполным", where="answer"),
        rule(SKIP, r"\*\*Complete[^*\n]*:\*\* no - \d+ same-name call[^\n]*", "однофамильцы: адаптер пропускает фразу намеренно"),
        rule(SKIP, r"\*\*Complete[^*\n]*:\*\* no - [^\n]*|\*\*(?:Search stopped early|Scan incomplete):\*\*[^\n]*|the search is incomplete", DUP),
        rule(MARK, r"\[OUTPUT TRUNCATED\]", "ответ обрезан по размеру", last=True),
        rule(MARK, r'"hasMore":\s*true', "выдача обрезана, следующей страницы не было", last=True),
        rule(SKIP, r"truncated: true\s+nextStartLine: \d+[^\n]*(?:\n[^\n]*)?", "дочитано следующим вызовом", ops=("O6.3",), tool="read_module_source"),
        # раздел описания обрезан на 200 строках; в других операциях спрошен может быть не этот раздел, там фраза остаётся неразобранной
        rule(MARK, r"\d+ more content items omitted[^|\n]*", "раздел обрезан: «N more content items omitted (section capped at 200)»", ops=("O19.5",)),
    ],
}

# для всех серверов, до правил сервера: слово есть, а пометки нет
COMMON = [
    rule(SKIP, r'"AutoMarkIncomplete"', "свойство элемента формы"),
    rule(SKIP, r'\\*"?partial\\*"?\s*:\s*(?:false|null)|incomplete\w*\\*"\s*:\s*(?:\[\s*\]|false|0|null)', "поле есть, значение «нет»"),
    rule(SKIP, r"неполн\w+ (?:рабоч\w+ )?времен\w*", "реквизит конфигурации о неполном рабочем времени"),
    rule(SKIP, r"работа по неполной ставке|Регистрация не завершена", "синоним функциональной опции"),
    rule(SKIP, r"[а-яёa-z\d_]+не(?:полн|учтен|заверш)\w*|(?-i:Не[Пп]олн\w*[А-ЯЁ]\w*)", "часть имени метода, объекта или переменной"),
]
# список раннера (probe.MARK)
MARK_WORDS = re.compile(r"неполн\w*|не полн\w*|не учтен\w*|могли остаться|не заверш\w+|показан\w* (?:первые|только)[^\n]{0,20}|\"complete\"\s*:\s*false|incomplete|\bpartial|"
                        r"truncated\W{1,6}true|has_?more\W{1,6}true|not all |there may be more|\d+ more [^|\n]{1,40} omitted|skipped_\w+|too_large|\"warnings?\"\s*:\s*\[\s*[{\"]", re.I)
MORE_WORDS = {"bslan": re.compile(r'"code":\s*"(?!modality_degraded)[a-z_]+"')}      # коды причин: новый код не должен пройти молча (у modality_degraded смысл в detail)
CLIP = "\n...\n"                 # wire.clip: от длинного ответа остаются 2000 знаков начала и 2000 конца
KEPT = 12                        # probe.replies хранит первые 12 ответов


def fits(r, row, tool):
    return (r["ops"] is None or row["op"] in r["ops"]) and row["op"] not in r["not_ops"] and (r["tool"] is None or re.fullmatch(r["tool"], tool or ""))


def last_value(r, text):
    """склеенные страницы -> True: последняя страница неполная, False: полная, None: последней страницы в сохранённом тексте нет"""
    ms = list(r["rx"].finditer(text))
    if not ms or ms[-1].group(1).lower() == "true":
        return False
    return True if CLIP not in text or ms[-1].start() > text.index(CLIP) else None


def read_text(text, row, rules, tool, is_last):
    """один кусок текста -> ([(правило, вид)], [неразобранные слова])"""
    taken, got = [], []
    free = lambda m: all(m.end() <= a or m.start() >= b for a, b in taken)
    for r in rules:
        if r["final"] or not fits(r, row, tool):
            continue
        for m in r["rx"].finditer(text):
            if m.end() == m.start() or not free(m) or r["check"] and not r["check"](m):
                continue
            taken.append(m.span())
            if r["why"]:
                got.append((r, SKIP if r["last"] and not is_last else r["kind"]))
    words = [MARK_WORDS] + [x for sv, x in MORE_WORDS.items() if sv == row["server"]]
    return got, [quote(text, m) for x in words for m in x.finditer(text) if free(m)]


def quote(text, m):
    return re.sub(r"\s+", " ", text[max(0, m.start() - 80):m.end() + 80])


def read_row(row):
    """строка прогона -> {"MARK": [причина], "SKIP": [...], "CONST": [...], "unsorted": [цитата], "unseen": [причина]}"""
    sv, out = row["server"], {MARK: [], SKIP: [], CONST: [], "unsorted": [], "unseen": []}
    rules = RULES[sv]
    add = lambda k, x: x in out[k] or out[k].append(x)
    a = row.get("answer")
    if isinstance(a, dict) and a.get("partial"):
        told = str(a["partial"])
        for r in rules:
            if r["where"] == "answer" and fits(r, row, None) and r["rx"].search(told):
                add(r["kind"], r["why"] if r["kind"] == CONST else f"{r['why']}: {told[:160]}")
                break
        else:
            add("unsorted", "answer.partial: " + told[:200])
    reply = COMMON + [r for r in rules if r["where"] == "reply"]
    ps = row.get("replies") or []
    ends = {(p["tool"], p.get("to")): i for i, p in enumerate(ps)}
    lost = row.get("calls", 0) > len(ps) >= KEPT                      # последних вызовов в файле нет
    for i, p in enumerate(ps):
        is_last = ends[p["tool"], p.get("to")] == i
        why_told, bare = False, None
        for text in [p["text"], *p["marks"]]:
            got, left = read_text(text, row, reply, p["tool"], is_last)
            why_told = why_told or any(r not in COMMON for r, _ in got)
            m = NEUTRAL.search(text) if sv == "bslan" else None
            bare = bare or m and quote(text, m)
            for r, kind in got:
                if r["last"] and is_last and lost:
                    add("unseen", r["why"])
                else:
                    add(kind, "дочитано следующим вызовом" if r["last"] and kind == SKIP else r["why"])
            for x in left:
                add("unsorted", x)
        if bare and not why_told:
            add("unsorted", bare)
        for r in reply:
            if r["final"] and fits(r, row, p["tool"]) and is_last:
                v = last_value(r, p["text"])
                if v is not False:
                    add("unseen" if v is None or lost else r["kind"], r["why"])
    return out


# ---------------------------------------------------------------- прогон

def load(path):
    """раннер переписывает файл после каждого вопроса: чтение посреди записи повторяется"""
    for left in (3, 2, 1, 0):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, PermissionError):
            if not left:
                raise
            time.sleep(0.5)


def rejudge(rows, questions):
    """вердикты по действующим настройкам, как в places.scored"""
    o = w.opts(); Q = {q["id"]: w.with_settings(q, o) for q in questions}
    for r in rows:
        if r["id"] in Q and (r.get("answer") is not None or not r.get("error")) and (r.get("n_answer") or 0) <= 200:
            r["verdict"] = w.score(Q[r["id"]], r.get("answer"))["verdict"]
    return rows


op_key = lambda op: [int(x) for x in op[1:].split(".")]
way = lambda r: f"{r['mode']}/{r['variant']}"


def collect(rows):
    """строки первого круга -> (marks.json одного сервера, [(строка, разбор)])"""
    seen = [(r, read_row(r)) for r in rows if r["round"] == 1]
    out = {}
    for r, got in seen:
        if got[MARK]:
            out.setdefault(r["id"], {})[way(r)] = "; ".join(got[MARK])
    return out, seen


def tally(rs):
    c = collections.Counter({"ok": "полных", "missed": "неполных"}.get(r["verdict"], "других") for r in rs)
    return ", ".join(f"{k} {c[k]}" for k in ("полных", "неполных", "других") if c[k])


def summary(sv, seen):
    lines, n = [], collections.Counter((r["op"], way(r)) for r, _ in seen)
    lines.append(f"\n## {sv}: ответов {len(seen)}, с пометкой {sum(bool(g[MARK]) for _, g in seen)}")
    for kind, title in ((MARK, "пометка о вопросе"), (CONST, "ПОСТОЯННАЯ ФРАЗА, ещё не разобрана"), (SKIP, "не засчитано"), ("unseen", "КОНЕЦ НЕ СОХРАНЁН, проверить руками")):
        by = collections.defaultdict(list)
        for r, g in seen:
            for why in g[kind]:
                by[r["op"], way(r), why.split(": ")[0] if kind == MARK else why].append(r)
        if by:
            lines.append(f"  {title}:")
        for (op, wy, why), rs in sorted(by.items(), key=lambda x: (op_key(x[0][0]), x[0][1:])):
            lines.append(f"    {op:6} {wy}  {len(rs)} из {n[op, wy]} ({tally(rs)})  {why}")
    left = [(r, x) for r, g in seen for x in g["unsorted"]]
    if left:
        lines.append(f"  НЕРАЗОБРАННОЕ, нужно правило ({len(left)}):")
        lines += [f"    {r['op']} {r['id']} {way(r)}: {x}" for r, x in left[:40]]
    return lines


def sources(d, sv, conf):
    """-> (файлы участника с текстом ответов, [что пропущено и почему]). Повтор первым, основной прогон после него: у вопроса из обоих
    файлов верна пометка того ответа, который стоит в таблице"""
    out, skipped = [], []
    for f in [f"r1-{sv}.json", *conf.get("files", {}).get(sv, [f"{sv}.json"])]:
        p = d / f
        if not p.exists():
            continue
        if f.startswith("r1-") and not w.repeat_ready(d, sv, conf):
            skipped.append(f"{f}: пропущен, стоит в repeat_wait")
        elif b'"replies"' in p.read_bytes():
            out.append(p)
        elif f.startswith("r1-"):
            skipped.append(f"{f}: пропущен, ответы не сохранены (запуск без --replies)")
    return out, skipped


def build(d, conf, qs):
    """-> (marks.json набора, {сервер: [(строка, разбор)]}, [что пропущено])"""
    marks, seen, notes = {}, {}, []
    for sv in RULES:
        files, skipped = sources(d, sv, conf)
        notes += skipped
        rows = {(r["id"], way(r)): r for p in files for r in load(p) if r["round"] == 1 and r.get("replies") is not None}
        if rows:
            marks[sv], seen[sv] = collect(rejudge(list(rows.values()), qs))
    return marks, seen, notes


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("run_dir"); ap.add_argument("--out", help="папка записей, если не задано")
    ap.add_argument("--questions", required=True); ap.add_argument("--rules")
    ap.add_argument("--conf", help="файл --conf из places.py: какие записи основные")
    sys.stdout.reconfigure(encoding="utf-8")               # before --help, which is in Russian
    a = ap.parse_args(); d = Path(a.run_dir)
    if a.rules:
        w.load_rules(a.rules)
    conf = json.loads(Path(a.conf).read_text(encoding="utf-8")) if a.conf else {}
    qs = json.loads(Path(a.questions).read_text(encoding="utf-8"))
    marks, seen, notes = build(d, conf, qs)
    for sv in marks:
        print("\n".join(summary(sv, seen[sv])))
    print(*notes, sep="\n")
    out = Path(a.out or d) / "marks.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{out}: " + ", ".join(f"{s} {sum(map(len, x.values()))}" for s, x in marks.items()))


if __name__ == "__main__":
    main()
