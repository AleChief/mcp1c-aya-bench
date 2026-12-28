"""Places of the MCP per operation.

In every operation the MCP that answered it take part. Place by speed: median time of the first answer to
a question on a warmed-up MCP (round 1), 1 = fastest. The repeated call is not used: code-index-mcp answers it from its
response cache, so round 2 would rate the cache. Penalty: 0.5 per error,
errors brought to 10 questions (errors / scored * 10 * 0.5; 15 questions, 1 error -> 0.33). Points = place + penalty;
fewer points rank higher. A refusal has no speed: its time is not in the median, an MCP that only refused has no place by speed.
No right answer: below everybody who has one, and no medal.
Totals: medals (1st, 2nd, 3rd), sum of places, and accuracy (ok / scored over all operations) beside them.
The disputed rules are switches in scoring.SETTINGS. A file of --conf names the run files and their replacements:
    {"questions": "questions.json", "rules": "rules.json", "files": {"regsorm": ["first.json", "repeat-of-some-operations.json"]},
     "marks": "marks.json", "partial_marks": {"bslan": ["../partial-bslan.jsonl", {"O8.1": "F"}]}}
The repeated run is r1-<server>.json in the run dir. With the setting repeat=require an answer counts only when it is right in both runs;
its time is always the one of the main run. "repeat_wait": ["regsorm"] in the file of --conf leaves a repeated run out.
"marks" is made by marks.py from the saved replies of both runs.
Without "files" the run dir holds one <server>.json per MCP.

    python olymp2/places.py runs/example --questions questions.json [--conf conf.json] [--out DIR] [--set ways=first ...]
                                                                 -> DIR/olymp.json, DIR/olymp.md (DIR: the run dir)
"""
import argparse
import collections
import datetime
import json
import statistics
import sys
import time
from pathlib import Path

import rows as rw
import scoring as w

PENALTY, NORM = 0.5, 10
NAME = {"regsorm": "code-index-mcp", "rlm": "rlm-tools-bsl", "feenlace": "mcp-1c", "unica": "unica", "bslan": "bsl-analyzer", "edt": "EDT-MCP"}
REFUSED = ("error", "unreadable")
UNREPEATED = "unrepeated"        # right in one of the two runs only (setting repeat): a whole error, whatever the marks say
op_key = lambda op: [int(x) for x in op[1:].split(".")]


def penalty(ok, scored):
    return (scored - ok) / scored * NORM * PENALTY


# ---------------------------------------------------------------- the rows of the runs

def read_rows(path):
    """the runner rewrites the file after every question: a read in the middle of it is repeated"""
    for left in (3, 2, 1, 0):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            if not left:
                raise
            time.sleep(0.5)


def read_runs(d, conf):
    """the files of the configuration -> (rows, notes). A later file replaces the operations it has as a whole"""
    out, notes, texts = [], [], collections.defaultdict(list)            # texts: файлы участника, где сохранён текст ответов
    for sv, files in conf["files"].items():
        rows = []
        for i, f in enumerate(files):
            p = d / f
            if not p.exists():
                notes.append(f"НЕТ ФАЙЛА {f} ({NAME[sv]}): " + ("подмены нет, остались прежние строки" if i else "нет основного прогона"))
                continue
            new = read_rows(p)
            if any(r["server"] != sv for r in new):
                raise ValueError(f"{f}: rows of another server than {sv}")
            if any(r.get("replies") is not None for r in new):
                texts[sv].append(p)
            ops = {r["op"] for r in new}
            stamp = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%d.%m %H:%M")
            notes.append(f"{f} ({NAME[sv]}, {stamp}): строк {len(new)}, операций {len(ops)}"
                         + (f", заменены целиком: {', '.join(sorted(ops, key=op_key))}" if i else ""))
            first = lambda rs: {(r["id"], r["variant"]) for r in rs if r["op"] in ops and r["round"] == 1}
            lost = first(rows) - first(new)
            if lost:
                notes.append(f"ВНИМАНИЕ: в {f} нет ответов, которые были в прежнем прогоне: " + ", ".join(f"{q} способ {v}" for q, v in sorted(lost)))
            rows = [r for r in rows if r["op"] not in ops] + new
        out += rows
    for sv, (f, ways) in conf.get("partial_marks", {}).items():
        if not (d / f).exists():
            notes.append(f"НЕТ ФАЙЛА {f}: пометки «неполный» у {NAME[sv]} не видны")
            continue
        marked = {json.loads(x)["vars"].get("object") for x in (d / f).read_text(encoding="utf-8").splitlines() if x.strip()}
        for r in out:
            if r["server"] == sv and ways.get(r["op"]) == r["mode"]:
                r["_marked"] = marked
    # второй круг (r1-*.json): строка повтора для настройки repeat. Пометки «неполный» из marks (marks.py) получают те же вопросы и способы,
    # у которых сохранён текст ответа (--replies): в самом основном прогоне или в повторе
    f = Path(conf["marks"]) if conf.get("marks") else None
    marks = json.loads(f.read_text(encoding="utf-8")) if f and f.exists() else None
    if f and marks is None:
        notes.append(f"НЕТ ФАЙЛА {f}: пометки взяты из основного прогона, соберите его через marks.py")
    for sv in conf["files"]:
        p = d / f"r1-{sv}.json"
        again = {}
        if w.repeat_ready(d, sv, conf):
            again = {(r["id"], r["mode"], r["variant"]): r for r in read_rows(p) if r["round"] == 1}
            if any(r.get("replies") is not None for r in again.values()):
                texts[sv].append(p)
        elif marks is not None:
            notes.append((f"ФАЙЛ r1-{sv}.json стоит в repeat_wait, не читался" if p.exists() else f"НЕТ ФАЙЛА r1-{sv}.json")
                         + ("" if texts[sv] else f": пометки {NAME[sv]} взяты из основного прогона"))
        known = marks is not None and sv in marks
        if marks is not None and texts[sv] and (not known or max(x.stat().st_mtime for x in texts[sv]) > f.stat().st_mtime):
            notes.append(f"ВНИМАНИЕ: {f.name} собран до {', '.join(x.name for x in texts[sv])} ({NAME[sv]}), запустите marks.py")
        for r in out:
            if r["server"] != sv:
                continue
            k = (r["id"], r["mode"], r["variant"])
            if k in again:
                r["_again"] = again[k]
            # пометка из повтора годится, только если ответ в нём тот же: у другого ответа и пометка своя
            twin = again.get(k, {})
            if known and (r.get("replies") is not None or twin.get("replies") is not None
                          and r.get("canon") == twin.get("canon")):
                r["_told"] = marks[sv].get(r["id"], {}).get(f"{r['mode']}/{r['variant']}")
    return [{**r, "_v": r["variant"]} for r in out], notes


def scored(rows, questions, o, tree=None):
    """the rows judged again by the questions as the settings read them -> (copies of the rows, notes)"""
    Q = {q["id"]: w.with_settings(q, o, tree) for q in questions}
    raw = {q["id"]: q for q in questions}
    out, notes = [], []

    def judge(r, notes):
        q = Q[r["id"]]; marked = r.pop("_marked", ())
        told = r.pop("_told", "")                        # "" - текста ответа нет, None - в нём пометки нет
        r["partial"] = told if told != "" and r.get("answer") is not None else w.partial_mark(r) or ("пометка сервера" if q["vars"].get("object") in marked else None)
        if r.get("answer") is not None or not r.get("error"):
            if (r.get("n_answer") or 0) > 200:               # the runner keeps 200 items: the verdict of the run stays
                if q is not raw[r["id"]] and r["round"] == 1:
                    notes.append(f"{r['id']} ({NAME[r['server']]}, способ {r['_v']}): сохранено 200 из {r['n_answer']} строк, вердикт прежний, настройки не применены")
            else:
                own = w.OWN_TRUTH.get((r["server"], r["id"]))
                r.update(w.score({**q, "truth": own} if own else q, r.get("answer")))
                if r["partial"] and r["verdict"] == "WRONG" and w.undercount(q, r["answer"]):
                    r["verdict"] = "missed"                  # the MCP says that it has not counted all: an incomplete answer, not a wrong one
        elif r["partial"] and r["round"] == 1:
            notes.append(f"{r['id']} ({NAME[r['server']]}): адаптер отбросил неполный ответ, содержания нет - засчитана ошибка")
        if r["partial"]:
            r["verdict"] = w.judge_partial(r["verdict"], o["partial_answer"])
        return r

    alone, broken = {}, []
    for r in rows:
        r = dict(r); again = r.pop("_again", None)
        same = {k: r[k] for k in ("_marked", "_told", "_v") if k in r}       # the marks belong to the question and the way, not to one run
        r = judge(r, notes)
        if o["repeat"] == "require" and r["round"] == 1:
            if again is None:
                alone.setdefault(r["server"], set()).add(r["id"])
            else:
                verdict = judge({**again, **same}, [])["verdict"]
                if "n/a" not in (r["verdict"], verdict) and (r["verdict"] == "ok") != (verdict == "ok"):
                    broken.append(f"{r['id']} ({NAME[r['server']]}, способ {r['_v']}): {r['verdict']}, в повторе {verdict}")
                    if not refused(r):                                       # a refusal stays one: its time must not count
                        r["verdict"] = UNREPEATED
        out.append(r)
    notes += [f"ПОВТОРА НЕТ: {NAME[sv]}, вопросов {len(ids)} - засчитаны по основному прогону"
              + (f": {', '.join(sorted(ids))}" if len(ids) <= 10 else "") for sv, ids in alone.items()]
    notes += [f"НЕ ПОВТОРИЛСЯ, засчитана ошибка: {x}" for x in broken]
    return out, notes


# ---------------------------------------------------------------- places

def two_servers(r):
    return str(r.get("vnote") or "").startswith("two servers")


def refused(r):
    """no answer at all. An incomplete answer the adapter threw away is not a refusal of the MCP: its time counts"""
    return r["verdict"] in REFUSED and r.get("answer") is None and not r.get("partial")


def credit(rs, ok, o):
    """right answers minus what false "incomplete" marks cost, plus what honest ones win back: penalty() takes it instead of ok"""
    if o["partial_answer"] != "scale":
        return ok
    marks = [r["verdict"] for r in rs if r["round"] == 1 and r.get("partial")]
    return ok - marks.count("ok") * w.MARK_FAULT["ok"] + marks.count("missed") * (1 - w.MARK_FAULT["missed"])


def ways_of(raw, o=None):
    """{(op, server): [way, ...]}: every way (adapter variant) with its accuracy and time"""
    o = o or w.opts()
    by, out = collections.defaultdict(list), collections.defaultdict(list)
    for r in raw:
        by[r["op"], r["server"], r["_v"]].append(r)
    for (op, sv, v), rs in sorted(by.items()):
        st = next(iter(rw.stats(rs).values()))
        if not st["scored"]:
            continue
        first = [r for r in rs if r["round"] == 1]
        ms = [r["ms"] for r in first if not refused(r) and r["ms"] is not None]
        ms = round(statistics.median(ms), 1) if ms else None
        worth = credit(rs, st["ok"], o)
        out[op, sv].append({"mode": rs[0]["mode"], "variant": v, "ok": st["ok"], "credit": worth, "scored": st["scored"], "ms": ms, "repeat_ms": st["warm_ms"],
                            "tool": st["tool"], "two_servers": any(map(two_servers, rs)), "refusals": sum(map(refused, first)),
                            "partial": sum(bool(r.get("partial")) for r in first), "_rank": rw.rank({**st, "ok": worth, "cold_ms": ms if ms is not None else st["cold_ms"]})})
    return out


def choose(ways, o):
    """the ways that may give the place: the best of each mode, or the first one (of mcp-1c with two servers - the first with two)"""
    if o["ways"] == "first":
        two = [x for x in ways if x["two_servers"]] if o["feenlace_servers"] == "two" else []
        return [min(two or ways, key=lambda x: x["variant"])]
    return [max((x for x in ways if x["mode"] == m), key=lambda x: x["_rank"]) for m in sorted({x["mode"] for x in ways})]


def speed_places(ms, tie):
    """{server: ms} -> {server: place}. With a tie those close to the fastest of their group share its place (1, 1, 3)"""
    out, head = {}, None
    for i, sv in enumerate(sorted(ms, key=ms.get), 1):
        if head and tie and (ms[sv] - ms[head] <= w.TIE_MS or ms[sv] <= ms[head] * (1 + w.TIE_SHARE)):
            out[sv] = out[head]
        else:
            out[sv], head = i, sv
    return out


def rank_op(cells, o=None):
    """cells: {server: [{"mode", "ok", "scored", "ms", "tool"}, ...]} -> rows sorted by final place. ms None: only refusals"""
    o = o or w.opts()
    slow = lambda v: float("inf") if v["ms"] is None else v["ms"]
    # one mode per MCP, the most accurate (then the faster): its time gives the speed place, its errors the penalty
    best = {sv: min(vs, key=lambda v: (penalty(v.get("credit", v["ok"]), v["scored"]), slow(v))) for sv, vs in cells.items() if vs}
    speed = speed_places({sv: b["ms"] for sv, b in best.items() if b["ms"] is not None}, o["tie_speed"] == "on")
    rows, keys = [], {}
    for sv, b in best.items():
        p = penalty(b.get("credit", b["ok"]), b["scored"])
        points = round(speed[sv] + p, 2) if sv in speed else None
        rows.append({"server": sv, "speed_place": speed.get(sv), "penalty": round(p, 2), "points": points, **{k: x for k, x in b.items() if k[0] != "_"}})
        keys[sv] = (not b["ok"], float("inf") if points is None else points, round(p, 2) if o["tie_errors"] == "on" else 0,
                    0 if o["tie_errors"] == "share" and points is not None else speed.get(sv, 99))
    rows.sort(key=lambda r: (keys[r["server"]], slow(r)))
    for i, r in enumerate(rows, 1):
        same = (o["tie_speed"] == "on" or o["tie_errors"] == "share") and i > 1 and keys[r["server"]] == keys[rows[i - 2]["server"]]
        r["place"] = rows[i - 2]["place"] if same else i
        r["medal"] = r["place"] if r["place"] <= 3 and r["ok"] else None
    return rows


# Operations an MCP does not offer at all: it does not take part and gets neither a place nor errors. Only what the MCP itself
# says or documents belongs here; a tool that exists and answers wrongly stays in the table with its errors.
NO_DATA = {
    ("O19.1", "feenlace"): "metadata_summary предупреждает: URLTemplate не разбирается",
    ("O19.2", "feenlace"): "metadata_summary предупреждает: Operation не разбирается",
    ("O19.5", "feenlace"): "состав плана обмена (Content.xml) не читается",
    ("O4.4", "unica"): "нужен внешний сервис эмбеддингов, на стенде его нет",
}


# Operations without a truth file: nobody can be judged, so an error of one MCP must not bring the operation into the table
UNSCORED = {"O4.4": "эталона нет, ответы не оцениваются"}


def duels(ops):
    """how many shared operations one MCP is placed above another: does not depend on coverage or on the number of rivals"""
    out = {}
    for o in ops:
        for i, a in enumerate(o["rows"]):
            for b in o["rows"][i + 1:]:
                if a["place"] < b["place"]:
                    out[(a["server"], b["server"])] = out.get((a["server"], b["server"]), 0) + 1
    return out


def no_data(raw):
    """NO_DATA for the operations of this run, without those a newer version of the MCP does answer: one right answer is enough"""
    answered = {(r["op"], r["server"]) for r in raw if r["verdict"] in ("ok", UNREPEATED) and r.get("total")}
    asked = {r["op"] for r in raw}
    return {k: why for k, why in NO_DATA.items() if k not in answered and k[0] in asked}


def places(raw, labels, o=None):
    """judged rows -> (operations with places, operations of one MCP or too few of them)"""
    o = o or w.opts()
    off = no_data(raw)                                       # before the ways are cut: two servers may answer what one cannot
    if o["feenlace_servers"] == "one":
        raw = [r for r in raw if not two_servers(r)]
    ways, least = ways_of(raw, o), 3 if o["two_participants"] == "skip" else 2
    ops, solo = [], []
    for op in sorted({r["op"] for r in raw} - UNSCORED.keys(), key=op_key):
        c = {sv: ways[op, sv] for sv in NAME if (op, sv) in ways and (op, sv) not in off}
        if len(c) >= least:
            rows = rank_op({sv: choose(x, o) for sv, x in c.items()}, o)
            for r in rows:
                r["other_ways"] = [{k: v for k, v in x.items() if k[0] != "_"} for x in c[r["server"]] if x["variant"] != r["variant"]]
            ops.append({"op": op, "label": labels.get(op), "rows": rows})
        elif c:
            solo.append({"op": op, "label": labels.get(op), "servers": sorted(c)})
    return ops, solo


def standings(ops):
    tot = {}
    for o in ops:
        for x in o["rows"]:
            t = tot.setdefault(x["server"], {"medals": [0, 0, 0], "places": 0, "norm": 0.0, "ops": 0, "ok": 0, "scored": 0})
            t["ops"] += 1; t["places"] += x["place"]; t["norm"] += (x["place"] - 1) / (len(o["rows"]) - 1); t["ok"] += x["ok"]; t["scored"] += x["scored"]
            if x["medal"]:
                t["medals"][x["medal"] - 1] += 1
    return sorted(tot.items(), key=lambda kv: tuple(-m for m in kv[1]["medals"]) + (kv[1]["places"] / kv[1]["ops"],))


# ---------------------------------------------------------------- the report

def fmt_ms(ms):
    return "только отказы" if ms is None else f"{ms:.0f} мс" if ms >= 10 else f"{ms:.1f} мс"


def fmt_row(x):
    points = "без места по скорости" if x["points"] is None else f"{x['points']:.2f} = {x['speed_place']} + {x['penalty']:.2f}"
    marks = [f"{x['tool']} {x['mode']}"] + (["два сервера"] if x["two_servers"] else []) + ([f"с пометкой «неполный»: {x['partial']}"] if x["partial"] else []) \
        + ([f"отказов: {x['refusals']}"] if x["refusals"] else []) + ([] if x["medal"] or x["ok"] else ["верных нет, без медали"])
    return f"{x['place']}. {NAME[x['server']]} {points} ({x['ok']}/{x['scored']}, {fmt_ms(x['ms'])}, {', '.join(marks)})"


def report(ops, solo, unable, notes, labels, o):
    """-> the lines of olymp.md; the first part (up to the operations) is what main() prints"""
    st = standings(ops)
    two = sum(x["two_servers"] for op in ops for x in op["rows"])
    md = [f"Операций в зачёте: {len(ops)} (из них с двумя участниками: {sum(len(x['rows']) == 2 for x in ops)}); "
          f"участников меньше, чем нужно: {len(solo)}", "",
          "| MCP | 1 | 2 | 3 | операций | среднее место | норм. место | точность |", "|---|---|---|---|---|---|---|---|"]
    for sv, t in st:
        md.append(f"| {NAME[sv]}{'*' if sv == 'feenlace' and two else ''} | {t['medals'][0]} | {t['medals'][1]} | {t['medals'][2]} | {t['ops']} | "
                  f"{t['places'] / t['ops']:.2f} | {t['norm'] / t['ops']:.2f} | {t['ok']}/{t['scored']} ({100 * t['ok'] / t['scored']:.1f} %) |")
    if two:
        md += ["", f"\\* нужны две копии сервера: одна на типовой, вторая на расширении. Так получен результат в {two} операциях."]
    dl, sv = duels(ops), [x for x, _ in st]
    md += ["", "Личные встречи (в скольких общих операциях MCP строки выше MCP столбца):", "",
           "| | " + " | ".join(NAME[x] for x in sv) + " |", "|---|" + "---|" * len(sv)]
    md += [f"| {NAME[a]} | " + " | ".join("" if a == b else f"{dl.get((a, b), 0)}:{dl.get((b, a), 0)}" for b in sv) + " |" for a in sv]
    md += ["", "Настройки: " + ", ".join(f"{k}={v}" for k, v in o.items()), "", "Файлы и замечания:", ""] + [f"- {n}" for n in notes]
    head = len(md)
    md += ["", "| Операция | Участников | Места (очки = место по скорости + штраф; верно/оценено; время) |", "|---|---|---|"]
    md += [f"| {x['op']} {x['label']} | {len(x['rows'])} | " + "; ".join(map(fmt_row, x["rows"])) + " |" for x in ops]
    rest = [(x, r) for x in ops for r in x["rows"] if r["other_ways"]]
    if rest:
        md += ["", "Остальные способы (место дал способ слева):", "", "| Операция | MCP | В зачёте | Остальные |", "|---|---|---|---|"]
        one = lambda y: f"{y['ok']}/{y['scored']}, {fmt_ms(y['ms'])}, способ {y['variant']}{', два сервера' if y['two_servers'] else ''}"
        md += [f"| {x['op']} | {NAME[r['server']]} | {one(r)} | " + "; ".join(map(one, r["other_ways"])) + " |" for x, r in rest]
    if solo:
        md += ["", "Не в зачёте, мало участников: " + "; ".join(f"{s['op']} {s['label']} - {', '.join(NAME[x] for x in s['servers'])}" for s in solo)]
    if unable:
        md += ["", "Нет таких данных: " + "; ".join(f"{op} {labels.get(op)} - {NAME[s]} ({why})" for op, s, why in unable)]
    return md, head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir"); ap.add_argument("--out", help="where to write, the run dir by default")
    ap.add_argument("--questions", help="the question file; --conf may name it instead"); ap.add_argument("--conf", help="run files and replacements, see above")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE", help="try a setting without changing scoring.SETTINGS")
    a = ap.parse_args()
    o, d = w.opts(**dict(x.split("=", 1) for x in a.set)), Path(a.run_dir)
    out = Path(a.out or d)
    conf = json.loads(Path(a.conf).read_text(encoding="utf-8")) if a.conf else {}
    conf.setdefault("files", {s: [f"{s}.json"] for s in NAME if (d / f"{s}.json").exists()})
    beside = lambda f: Path(a.conf).parent / f
    if not a.questions and not conf.get("questions"):
        ap.error("--questions FILE, or \"questions\" in --conf")
    if conf.get("rules"):
        w.load_rules(beside(conf["rules"]))
    qs = json.loads(Path(a.questions or beside(conf["questions"])).read_text(encoding="utf-8"))
    labels = {q["op"]: q["label"] for q in qs}
    if conf.get("marks"):
        conf["marks"] = str(beside(conf["marks"]))
    rows, notes = read_runs(d, conf)
    if not rows:
        raise SystemExit(f"no rows of a run in {d}")
    raw, more = scored(rows, qs, o)
    notes += more
    unable = [[op, s, why] for (op, s), why in no_data(raw).items() if op not in UNSCORED]
    notes += [f"{op} {labels.get(op)}: не в зачёте, {why}" for op, why in UNSCORED.items() if op in {r["op"] for r in raw}]
    ops, solo = places(raw, labels, o)
    out.mkdir(parents=True, exist_ok=True)
    (out / "olymp.json").write_text(json.dumps({"settings": o, "notes": notes, "ops": ops, "solo": solo, "unable": unable, "standings": standings(ops),
                                                "duels": [[a, b, n] for (a, b), n in sorted(duels(ops).items())]}, ensure_ascii=False, indent=1),
                                    encoding="utf-8")
    md, head = report(ops, solo, unable, notes, labels, o)
    (out / "olymp.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(md[:head]))


if __name__ == "__main__":
    main()
