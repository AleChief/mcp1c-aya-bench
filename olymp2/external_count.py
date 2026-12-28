"""Сводка по внешним отчётам и обработкам из записей external_run.py. Правила - в METHODOLOGY.md.

    python olymp2/external_count.py <папка записей> [--day 1]        -> external.json в той же папке и таблицы на экране

Записи называются <mcp>-<номер запуска>.json. Вопрос засчитан, если один и тот же способ верен во всех запусках, где он спрошен.
--day N: запуск N шёл на занятой машине. Вызов, который в нём не уложился в срок, попыткой не считается, и тогда нужны два верных ответа в
остальных запусках. Без --day такой вызов - обычная ошибка. Правило одно для всех MCP.
"""
import argparse
import collections
import json
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import external as X  # noqa: E402

NAME = {"regsorm": "code-index-mcp", "bslan": "bsl-analyzer", "rlm": "rlm-tools-bsl", "feenlace": "mcp-1c", "unica": "unica"}
KINDS = [("список, состав и реквизиты объектов", ("O1.2", "O2.1", "O2.2")), ("реквизиты формы", ("O11.2",)), ("схема СКД", ("O12.2", "O12.3")),
         ("методы и строки кода", ("O5.1", "O6.4", "O3.4")), ("поиск по тексту XML", ("O3.7",)), ("кто вызывает метод", ("O7.1",)),
         ("что вызывает метод, путь вызовов", ("O7.2", "O7.4")), ("где используется объект", ("O8.1", "O8.3")), ("таблицы в запросах", ("O8.2", "O14.1"))]
# вызов не дошёл до MCP, был остановлен по времени или оборвался, и MCP сам говорит, что исход неизвестен
NO_ANSWER = ("submit_not_delivered", "did not reach the daemon", "outcome_uncertain", "timed out after 300 seconds")

# чем получен ответ. «Инструмент»: MCP сам назвал объект, метод, место вызова, таблицу. «Текст»: он нашёл строки или прочитал файл, а ответ
# собрал адаптер. Способы адаптеров, где ответ собран из текста: (MCP, операция) -> номера способов
TEXT = {("regsorm", "O14.1"): {0}, ("regsorm", "O8.2"): {1},
        ("rlm", "O14.1"): {1}, ("rlm", "O8.2"): {1},
        ("unica", "O7.1"): {0}, ("unica", "O14.1"): {0}, ("unica", "O12.3"): {0},
        ("bslan", "O12.3"): {0},
        ("feenlace", "O14.1"): {0}, ("feenlace", "O5.1"): {0}, ("feenlace", "O8.1"): {0}, ("feenlace", "O8.2"): {0}}
# способы из external_ways.py, где ответ всё же называет сам инструмент; остальные способы оттуда - «текст»
READY_ADDED = {("rlm", "O6.4"), ("rlm", "O3.4"), ("unica", "O8.3"), ("unica", "O7.4"), ("bslan", "O1.2"), ("bslan", "O8.1"), ("bslan", "O8.3")}


def kind(s, r, own={}):
    """«инструмент» или «текст». own: сколько способов у операции в самом адаптере, до external_ways.py"""
    if s not in own:
        own[s] = {op: len(v) for op, v in X.load(s)[2].ADAPTERS.items()}
    if r["variant"] >= own[s].get(r["op"], 0):
        return "инструмент" if (s, r["op"]) in READY_ADDED and "вызовы из текста метода" not in (r.get("vnote") or "") else "текст"
    return "текст" if r["variant"] in TEXT.get((s, r["op"]), ()) else "инструмент"


def judge(s, runs, day=None):
    """runs: {номер запуска: строки}. -> {вопрос: (операция, путь или None, время, засчитан ли без запуска на занятой машине)}"""
    op, asked, ways, idle = {}, collections.defaultdict(set), collections.defaultdict(dict), set()
    for n, rows in runs.items():
        for r in rows:
            i, way = r["id"], (r["id"], str(r.get("mode")), str(r.get("variant")))
            op[i] = r["op"]; asked[i].add(n)
            if n == day and any(x in f"{r.get('error')} {r.get('raw')}" for x in NO_ANSWER):
                idle.add((n, way))
            else:
                ways[way][n] = r
    out = {}
    for i in op:
        fit = []
        for way, by in ways.items():
            if way[0] != i:
                continue
            good = {n for n, r in by.items() if r["verdict"] == "ok"}
            here = {n for n in asked[i] if (n, way) not in idle}
            if good == here and (len(here) > 1 or len(runs) == 1):       # верен во всех попытках; одной мало, если запусков было больше
                fit.append((kind(s, by[min(good)]), statistics.median(by[n]["ms"] for n in good), day in asked[i] and day not in by))
        out[i] = (op[i], *min(fit, default=(None, None, False)))       # «инструмент» по алфавиту раньше «текста», дальше - быстрее
    return out


def part(got):
    """вопросы -> сколько верно, каким путём, медиана времени верных"""
    c, ms = collections.Counter(k for _, k, _, _ in got), [t for _, k, t, _ in got if k]
    return {"asked": len(got), "ok": len(got) - c[None], "tool": c["инструмент"], "text": c["текст"], "none": c[None],
            "ms": round(statistics.median(ms), 1) if ms else None}


def count(folder, day=None, files=None):
    """-> {"mcp": [...], "kinds": [...]}. files: {MCP: {номер запуска: файл}}, по умолчанию <mcp>-<номер>.json папки"""
    if files is None:
        files = {s: {int(m[1]): f for f in sorted(Path(folder).glob(f"{s}-*.json")) if (m := re.fullmatch(rf"{s}-(\d+)\.json", f.name))} for s in NAME}
    res = {s: judge(s, {n: json.loads(Path(f).read_text(encoding="utf-8")) for n, f in fs.items()}, day) for s, fs in files.items() if fs}
    rest = sorted({x[0] for v in res.values() for x in v.values()} - {o for _, ops in KINDS for o in ops})
    kinds = []
    for name, ops in [*KINDS, *((o, (o,)) for o in rest)]:               # операция, которой нет в KINDS, стоит в таблице под своим кодом
        rows = {s: [x for x in v.values() if x[0] in ops] for s, v in res.items()}
        if any(rows.values()):
            kinds.append({"kind": name, "ops": list(ops), "rows": [{"server": s, "mcp": NAME[s], **part(got)} for s, got in rows.items()]})
    return {"mcp": [{"server": s, "mcp": NAME[s], "runs": len(files[s]), **part(list(v.values())), "without_day": sum(x[3] for x in v.values())} for s, v in res.items()],
            "kinds": kinds}


def ms_text(ms):
    if ms is None:
        return "-"
    x, unit = (ms, "мс") if ms < 1000 else (ms / 1000, "с")
    return (f"{x:.0f}" if unit == "мс" and x >= 10 else f"{x:.1f}").replace(".", ",") + " " + unit


def tables(d):
    """-> (общая таблица, таблица по видам вопросов) в Markdown"""
    line = lambda cells: "| " + " | ".join(map(str, cells)) + " |"
    head = lambda *cells: [line(cells), "|" + "---|" * len(cells)]
    total = head("MCP", "Верно", "Инструментом", "По тексту", "Нет верного ответа", "Медиана времени")
    total += [line([x["mcp"], f"{x['ok']} из {x['asked']}", x["tool"], x["text"], x["none"], ms_text(x["ms"])]) for x in d["mcp"]]
    way = lambda r: ", ".join(f"{w} {r[k]}" for w, k in (("инструмент", "tool"), ("текст", "text"), ("нет", "none")) if r[k]) + (f" ({ms_text(r['ms'])})" if r["ms"] else "")
    kinds = head("О чём вопрос", *(x["mcp"] for x in d["mcp"]))
    for k in d["kinds"]:
        by = {r["server"]: r for r in k["rows"]}
        kinds.append(line([k["kind"], *(way(by[x["server"]]) if by[x["server"]]["asked"] else "-" for x in d["mcp"])]))
    return "\n".join(total), "\n".join(kinds)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path); ap.add_argument("--day", type=int, help="номер запуска, который шёл на занятой машине")
    a = ap.parse_args()
    d = count(a.folder, a.day)
    if not d["mcp"]:
        raise SystemExit(f"{a.folder}: нет файлов <mcp>-<номер>.json")
    (a.folder / "external.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("\n\n".join(tables(d)))


if __name__ == "__main__":
    main()
