"""How much two passes of one question set differ: the noise below which a difference between MCP means nothing.

    python olymp2/spread.py <pass A> <pass B> --questions questions.json [--out DIR] [--min 2]   -> DIR/spread.json, DIR/spread.md

A pass is a folder with <server>.json of probe.py; DIR is pass B by default. Only the answers present in both passes
count: same MCP, question, mode and variant. Both passes are scored against the same questions file, so a changed verdict
is a changed answer, not a changed truth.
  * verdicts: first answers (round 1) whose verdict differs, and which;
  * time of the first answer: spread = slower / faster of the two (>= 1), median and p90 (nearest rank); shift = median B / A,
    which shows that one whole pass was slower. Failed answers (error, unreadable) have no time worth comparing;
  * places: operations of places (same rule) where at least one MCP gets another place, and where the first one changes.
"""
import argparse, collections, json, math, statistics, sys
from pathlib import Path

import rows as rw
import places as ol
from rows import FAILED, op_key

RESOLUTION_MS = 0.1      # times are stored to 0.1 ms; a stored 0.0 is "less than that"


def key(r):
    return (r["server"], r["op"], r["mode"], r["_v"], r["id"])


def p90(xs):
    return sorted(xs)[math.ceil(0.9 * len(xs)) - 1]


def times(pairs):
    ms = [(max(a["ms"], RESOLUTION_MS), max(b["ms"], RESOLUTION_MS)) for a, b in pairs
          if a["ms"] is not None and b["ms"] is not None and not {a["verdict"], b["verdict"]} & FAILED]
    if not ms:
        return {"n": 0, "median": None, "p90": None, "shift": None}
    spread = [max(x) / min(x) for x in ms]
    return {"n": len(ms), "median": round(statistics.median(spread), 3), "p90": round(p90(spread), 3),
            "shift": round(statistics.median(b / a for a, b in ms), 3)}


def compare(rows_a, rows_b, ops_def, least=2):
    A, B = ({key(r): r for r in rs if r["round"] == 1} for rs in (rows_a, rows_b))
    common = set(A) & set(B)
    pairs = [(A[k], B[k]) for k in sorted(common)]
    changed = [{"server": a["server"], "op": a["op"], "mode": a["mode"], "variant": a["_v"], "id": a["id"], "a": a["verdict"],
                "b": b["verdict"]} for a, b in pairs if a["verdict"] != b["verdict"]]
    per = {}
    for sv in rw.SERVERS:
        ps = [p for p in pairs if p[0]["server"] == sv]
        if ps:
            per[sv] = {"answers": len(ps), "changed": sum(c["server"] == sv for c in changed), "ms": times(ps)}
    by_op = collections.defaultdict(list)
    for p in pairs:
        by_op[p[0]["op"]].append(p)
    ops = {op: {"answers": len(ps), "changed": sum(c["op"] == op for c in changed), "ms": times(ps)}
           for op, ps in sorted(by_op.items(), key=lambda x: op_key(x[0]))}
    opts = ol.w.opts(two_participants="count" if least < 3 else "skip")
    PA, PB = ({o["op"]: {r["server"]: r["place"] for r in o["rows"]}
               for o in ol.places([r for r in rs if key(r) in common], ops_def, opts)[0]} for rs in (rows_a, rows_b))
    moved, members = [], []
    for op in sorted(set(PA) | set(PB), key=op_key):
        x, y = PA.get(op, {}), PB.get(op, {})
        if set(x) != set(y):                               # an MCP with no scored answer in one pass: places are of other sets
            members.append({"op": op, "a": x, "b": y})
        elif x != y:
            moved.append({"op": op, "a": x, "b": y, "first_changed": min(x, key=x.get) != min(y, key=y.get)})
    return {"answers": len(pairs), "only_a": len(set(A) - common), "only_b": len(set(B) - common),
            "verdicts": {"changed": len(changed), "list": changed}, "ms": times(pairs), "servers": per, "by_op": ops,
            "places": {"ops": len(set(PA) | set(PB)), "changed": len(moved), "first_changed": sum(m["first_changed"] for m in moved),
                       "list": moved, "other_members": members}}


def markdown(r):
    num = lambda x: "-" if x is None else f"{x:.2f}"
    p = r["places"]
    md = ["# Разброс двух проходов", "",
          f"Общих ответов: {r['answers']}; только в A: {r['only_a']}, только в B: {r['only_b']}. "
          f"Вердикт поменялся: {r['verdicts']['changed']}. Место меняется в {p['changed']} из {p['ops']} операций, "
          f"первое место - в {p['first_changed']}.", "",
          "Разброс - отношение большего времени первого ответа к меньшему; сдвиг - медиана B / A.", "",
          "| MCP | ответов | вердикт поменялся | разброс, медиана | разброс, p90 | сдвиг |", "|---|---|---|---|---|---|"]
    row = lambda name, x, n: f"| {name} | {x['answers']} | {n} | {num(x['ms']['median'])} | {num(x['ms']['p90'])} | {num(x['ms']['shift'])} |"
    md += [row(rw.NAME[sv], x, x["changed"]) for sv, x in r["servers"].items()] + [row("все", r, r["verdicts"]["changed"])]
    if r["verdicts"]["list"]:
        md += ["", "## Поменялся вердикт", "", "| Операция | MCP | режим | вопрос | A | B |", "|---|---|---|---|---|---|"]
        md += [f"| {c['op']} | {rw.NAME[c['server']]} | {c['mode']} | {c['id']} | {c['a']} | {c['b']} |"
               for c in sorted(r["verdicts"]["list"], key=lambda c: (op_key(c["op"]), c["server"], c["id"]))]
    order = lambda x: ", ".join(f"{n}. {rw.NAME[s]}" for s, n in sorted(x.items(), key=lambda kv: kv[1])) or "-"
    for title, xs in (("Поменялись места", p["list"]), ("Разный состав участников (в счёт мест не входит)", p["other_members"])):
        if xs:
            md += ["", f"## {title}", "", "| Операция | A | B |", "|---|---|---|"]
            md += [f"| {m['op']} | {order(m['a'])} | {order(m['b'])} |" for m in xs]
    return "\n".join(md) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--questions", required=True); ap.add_argument("--out")
    ap.add_argument("--min", type=int, default=2, choices=(2, 3), help="least MCP answering for the operation to count")
    a = ap.parse_args()
    r = compare(rw.load(Path(a.a), a.questions), rw.load(Path(a.b), a.questions), {}, a.min)
    if not r["answers"]:
        raise SystemExit("в проходах нет общих ответов")
    out = Path(a.out or a.b); out.mkdir(parents=True, exist_ok=True)
    (out / "spread.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    md = markdown(r)
    (out / "spread.md").write_text(md, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8"); print(md)


if __name__ == "__main__":
    main()
