"""Таблица мест по открытому примеру, одной командой, без MCP и без 1С:

    python olymp2/example/table.py [--set ways=first tie_speed=off ...]

Ответы и время в answers.json выдуманы, участники А, Б и В тоже: пример показывает подсчёт, а не чьи-то результаты.
Сверка и места считаются тем же кодом, что в замере: scoring.py и places.py.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import places  # noqa: E402
import scoring  # noqa: E402

NAME = {"a": "А", "b": "Б", "c": "В"}


def table(o):
    """-> (операции с местами, строки отчёта)"""
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    answers = json.loads((HERE / "answers.json").read_text(encoding="utf-8"))
    ops, labels = {q["id"]: q["op"] for q in questions}, {q["op"]: q["label"] for q in questions}
    rows = [{"server": x["server"], "id": x["id"], "op": ops[x["id"]], "ms": x["ms"], "answer": x["answer"], "error": None, "round": 1, "mode": "0",
             "variant": 0, "_v": 0, "tool": "demo", "canon": None} for x in answers]
    names, places.NAME = places.NAME, NAME
    try:
        raw, notes = places.scored(rows, questions, o)
        got, solo = places.places(raw, labels, o)
        return got, places.report(got, solo, [], ["ответы и время выдуманы", *notes], labels, o)[0]
    finally:
        places.NAME = names


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=VALUE", help="решить спорное правило иначе, см. SETTINGS в scoring.py")
    sys.stdout.reconfigure(encoding="utf-8")
    a = ap.parse_args()
    over = {"repeat": "off", **dict(x.split("=", 1) for x in a.set)}          # в примере один прогон, повтора нет
    print("\n".join(table(scoring.opts(**over))[1]))
