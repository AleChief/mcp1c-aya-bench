"""olymp2: adapters, timing, scoring and places on made-up replies. No MCP, no 1C, no dump, no machine.yaml."""
import argparse
import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "olymp2"))
import importlib  # noqa: E402

import build_index  # noqa: E402
import external  # noqa: E402
import external_count  # noqa: E402
import external_run  # noqa: E402
import marks  # noqa: E402
import places  # noqa: E402
import probe  # noqa: E402
import scoring as w  # noqa: E402
import spread  # noqa: E402
from bench import env  # noqa: E402
from bench.mcp_client import CallResult  # noqa: E402

NAME, VALUES = "СостоянияИнструмента", ["Новый", "Исправен", "Списан"]
QUESTION = {"id": "demo-enum-values", "op": "O2.4", "class": "enum-values", "label": "значения перечисления", "unit": "name",
            "vars": {"name": NAME}, "truth": VALUES}


def js(x):
    return json.dumps(x, ensure_ascii=False)


# what each MCP says about the values of the enumeration, in its own form
def reply_regsorm(tool, a, vals):
    return js({"result": {"full_name": a["full_name"], "attributes": {"enum_values": vals}}}), None


def reply_rlm(tool, a, vals):
    if tool != "rlm_execute":
        return js({"session_id": "s"}), None
    out = io.StringIO()                                    # the code the adapter sends is really run, on made-up helpers
    with contextlib.redirect_stdout(out):
        exec(a["code"], {"find_enum_values": lambda n: {"values": [{"name": x} for x in vals]}})
    return js({"stdout": out.getvalue()}), None


def reply_feenlace(tool, a, vals):
    return "## Перечисление\n\n```json\n" + js({"values": [{"name": x} for x in vals]}) + "\n```\n", None


def reply_unica(tool, a, vals):
    return "", {"ok": True, "data": {"at": a["at"], "items": [{"at": f"{a['at']}.{x}"} for x in vals]}}


def reply_bslan(tool, a, vals):
    return "# Перечисление", {"object": {"enum_values": [{"name": x} for x in vals]}}


def reply_edt(tool, a, vals):
    return ("# Metadata Details: Demo\n\n## Enum: " + NAME + "\n\n### Enum Values\n\n| Name | Synonym |\n|---|---|\n"
            + "".join(f"| {x} | {x} |\n" for x in vals)), None


SERVERS = {"regsorm": reply_regsorm, "rlm": reply_rlm, "feenlace": reply_feenlace, "unica": reply_unica, "bslan": reply_bslan, "edt": reply_edt}


class FakeMcp:
    def __init__(self, server, vals):
        self.reply, self.vals, self.tools = SERVERS[server], vals, []

    def call(self, tool, args, timeout=600):
        self.tools.append(tool)
        text, structured = self.reply(tool, args, self.vals)
        return CallResult(seconds=0.0, text=text, structured=structured)


def run(server, vals, out, rounds=1):
    """the rows probe.py writes for one question"""
    a = types.SimpleNamespace(server=server, rounds=rounds, modes=["0", "F"], ext=None, replies=True)
    base = {"server": server, "ws": str(ROOT / "no-dump"), "project": "Demo"}
    rows = []
    with contextlib.redirect_stdout(io.StringIO()):
        probe.run_rounds(FakeMcp(server, vals), a, importlib.import_module(f"adapters_{server}").ADAPTERS, [QUESTION], base, rows, out)
    return rows


class Adapters(unittest.TestCase):
    def test_every_mcp_gives_the_same_answer(self):
        with tempfile.TemporaryDirectory() as t:
            for sv in SERVERS:
                with self.subTest(sv):
                    for r in run(sv, VALUES, Path(t) / "x.json"):
                        self.assertEqual((r["verdict"], r["answer"], r["error"]), ("ok", VALUES, None))
                        self.assertGreaterEqual(r["ms"], sum(r["call_ms"]) - 0.2 * len(r["call_ms"]))     # the time of the whole question

    def test_a_missing_value_is_an_error_for_everybody(self):
        with tempfile.TemporaryDirectory() as t:
            for sv in SERVERS:
                self.assertEqual({r["verdict"] for r in run(sv, VALUES[:2], Path(t) / "x.json")}, {"missed"}, sv)

    def test_operations_are_described(self):
        for sv in SERVERS:
            for op, ways in importlib.import_module(f"adapters_{sv}").ADAPTERS.items():
                for x in ways:
                    self.assertIn(x["mode"], ("0", "F"), (sv, op))
                    self.assertTrue("run" in x or {"tool", "args", "norm"} <= set(x), (sv, op))


class Scoring(unittest.TestCase):
    CALLS = [["CommonModules/Выдача/Ext/Module.bsl", "Выдать"], ["CommonModules/Выдача/Ext/Module.bsl", "Вернуть"]]

    def q(self, **kw):
        return {"id": "demo", "class": "callers", "unit": "file+procedure", "truth": self.CALLS, **kw}

    def test_verdicts(self):
        extra = ["Catalogs/Кладовые/Ext/ObjectModule.bsl", "ПередЗаписью"]
        for ans, want in ((self.CALLS, "ok"), (self.CALLS[:1], "missed"), (self.CALLS + [extra], "extra"), ([extra], "WRONG"), (None, "unreadable"),
                          ({"not_found": True}, "WRONG")):
            self.assertEqual(w.score(self.q(), ans)["verdict"], want)

    def test_optional_item_is_neither_missed_nor_extra(self):
        q = self.q(truth=self.CALLS[:1], truth_optional=self.CALLS[1:])
        self.assertEqual([w.score(q, a)["verdict"] for a in (self.CALLS[:1], self.CALLS)], ["ok", "ok"])

    def test_missing_object(self):
        q = {"id": "demo", "class": "members", "unit": "name", "truth": {"not_found": True}}
        self.assertEqual([w.score(q, a)["verdict"] for a in ({"not_found": True}, [], ["Х"])], ["ok", "silent", "WRONG"])

    def test_source_of_an_item(self):
        q = self.q(truth_origin=["main", "ext"])
        s = w.score(q, {"items": self.CALLS, "origins": ["main", "main"]})
        self.assertEqual((s["verdict"], s["origin_wrong"]), ("ok", 1))

    def test_disputed_items_come_from_the_rules_file(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "rules.json"
            f.write_text(js({"items": {"intercept_instead": {"demo": [self.CALLS[1]]}}}), encoding="utf-8")
            try:
                w.load_rules(f)
                x = w.with_settings(self.q(), w.opts(intercept_instead="optional"))
                self.assertEqual((x["truth"], x["truth_optional"]), (self.CALLS[:1], self.CALLS[1:]))
                self.assertEqual(w.with_settings(self.q(), w.opts(intercept_instead="required"))["truth"], self.CALLS)
            finally:
                f.write_text("{}", encoding="utf-8"); w.load_rules(f)


def cell(ok, n, ms):
    return [{"mode": "0", "ok": ok, "scored": n, "ms": ms, "tool": "t"}]


class Places(unittest.TestCase):
    def test_penalty(self):
        self.assertEqual((round(places.penalty(14, 15), 2), places.penalty(12, 15), places.penalty(10, 10)), (0.33, 1.0, 0))

    def test_fast_with_errors_loses(self):
        rows = places.rank_op({"rlm": cell(6, 10, 1), "unica": cell(10, 10, 500)})
        self.assertEqual([(r["server"], r["points"]) for r in rows], [("unica", 2.0), ("rlm", 3.0)])

    def test_example_of_the_methodology(self):
        rows = places.rank_op({"rlm": cell(6, 10, 5), "edt": cell(10, 10, 8), "unica": cell(10, 10, 900)})
        self.assertEqual({r["server"]: (r["speed_place"], r["penalty"], r["points"], r["place"]) for r in rows},
                         {"rlm": (1, 2.0, 3.0, 2), "edt": (1, 0.0, 1.0, 1), "unica": (3, 0.0, 3.0, 2)})

    def test_close_time_shares_the_number(self):
        ms = {"a": 10, "b": 15, "c": 15.1, "d": 200, "e": 220, "f": 221}
        self.assertEqual(places.speed_places(ms, True), {"a": 1, "b": 1, "c": 3, "d": 4, "e": 4, "f": 6})
        self.assertEqual(places.speed_places(ms, False), {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 6})

    def test_equal_points_share_the_place(self):
        cells = {"rlm": cell(8, 10, 1), "unica": cell(10, 10, 9)}
        self.assertEqual([(r["points"], r["place"]) for r in places.rank_op(cells)], [(2.0, 1), (2.0, 1)])
        self.assertEqual(places.rank_op(cells, w.opts(tie_errors="on"))[0]["server"], "unica")
        rows = places.rank_op({"rlm": cell(8, 10, 1), "unica": cell(10, 10, 9)}, w.opts(tie_errors="off"))
        self.assertEqual(rows[0]["server"], "rlm")

    def test_no_right_answer_no_medal(self):
        rows = places.rank_op({"rlm": cell(0, 10, 1), "unica": cell(1, 10, 900)})
        self.assertEqual([(r["server"], r["medal"]) for r in rows], [("unica", 1), ("rlm", None)])

    def test_unknown_setting(self):
        for bad in ({"wayz": "best"}, {"ways": "worst"}):
            with self.assertRaises(ValueError):
                w.opts(**bad)


class Marks(unittest.TestCase):
    """an answer the MCP itself calls incomplete"""

    def penalty(self, answer, **over):
        rows = [{"server": sv, "id": QUESTION["id"], "op": "O2.4", "ms": 10.0, "answer": a, "error": None, "round": 1, "mode": "0", "variant": 0,
                 "_v": 0, "tool": "t", "canon": None} for sv, a in (("rlm", answer), ("edt", VALUES))]
        o = w.opts(**over)
        ops, _ = places.places(places.scored(rows, [QUESTION], o)[0], {}, o)
        return next(r["penalty"] for r in ops[0]["rows"] if r["server"] == "rlm")

    def test_scale(self):
        told = lambda items: {"items": items, "partial": "x"}
        got = [self.penalty(a) / 5 for a in (VALUES, told(VALUES), told(VALUES[:2]), VALUES[:2], told(VALUES + ["Лишний"]))]
        self.assertEqual(got, [0, 0.25, 0.5, 1, 1])
        self.assertEqual([self.penalty(told(x), partial_answer="content") / 5 for x in (VALUES, VALUES[:2])], [0, 1])

    def test_a_constant_phrase_is_a_mark_only_about_the_question(self):
        def row(op):
            return {"server": "regsorm", "round": 1, "id": "demo", "op": op, "mode": "0", "variant": 0, "verdict": "ok", "error": None, "answer": ["x"],
                    "calls": 1, "replies": [{"tool": "find_references", "text": "Входящие ссылки могут быть неполными", "marks": []}]}
        self.assertEqual([list(marks.collect([row(op)])[0]) for op in ("O8.3", "O1.4")], [["demo"], []])

    def test_marks_of_the_repeated_run_reach_the_table(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "q.json").write_text(js([QUESTION]), encoding="utf-8")
            for sv in ("regsorm", "edt"):
                for name in (sv, f"r1-{sv}"):
                    r = run(sv, VALUES, d / f"{name}.json")[0]
                    if sv == "regsorm":
                        told = {sv: {r["id"]: {f"{r['mode']}/{r['variant']}": "x"}}}
            (d / "marks.json").write_text(js(told), encoding="utf-8")
            (d / "conf.json").write_text(js({"questions": "q.json", "marks": "marks.json", "files": {sv: [f"{sv}.json"] for sv in ("regsorm", "edt")}}),
                                         encoding="utf-8")
            with mock.patch.object(sys, "argv", ["places.py", t, "--conf", str(d / "conf.json")]), mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())):
                places.main()
            got = json.loads((d / "olymp.json").read_text(encoding="utf-8"))["ops"][0]["rows"]
            self.assertEqual({x["server"]: x["penalty"] for x in got}, {"regsorm": 1.25, "edt": 0.0})


class Repeat(unittest.TestCase):
    """an answer counts when it is right in the main run and in the repeated one"""

    def rows(self, main, again):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for name, vals in (("rlm", main), ("r1-rlm", again)):
                if vals is not None:
                    run("rlm", vals, d / f"{name}.json")
                    got = json.loads((d / f"{name}.json").read_text(encoding="utf-8"))
                    for r in got:
                        r["ms"] = 10.0 if name == "rlm" else 999.0
                    (d / f"{name}.json").write_text(js(got), encoding="utf-8")
            return places.read_runs(d, {"files": {"rlm": ["rlm.json"]}})[0]

    def judged(self, main, again, **over):
        raw, notes = places.scored(self.rows(main, again), [QUESTION], w.opts(**over))
        return {r["verdict"] for r in raw}, {r["ms"] for r in raw}, " ".join(notes)

    def test_right_in_both_runs_only(self):
        short = VALUES[:2]
        for main, again, want in ((VALUES, VALUES, "ok"), (VALUES, short, places.UNREPEATED), (short, VALUES, places.UNREPEATED), (short, short, "missed")):
            verdicts, ms, notes = self.judged(main, again)
            self.assertEqual((verdicts, ms), ({want}, {10.0}))                 # the time is always the one of the main run
            self.assertEqual("НЕ ПОВТОРИЛСЯ" in notes, want == places.UNREPEATED)

    def test_switched_off(self):
        self.assertEqual(self.judged(VALUES, VALUES[:2], repeat="off")[0], {"ok"})

    def test_no_repeated_run(self):
        verdicts, _, notes = self.judged(VALUES, None)
        self.assertEqual(verdicts, {"ok"})
        self.assertIn("ПОВТОРА НЕТ", notes)

    def test_marks_of_both_runs(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for name in ("rlm", "r1-rlm"):
                run("rlm", VALUES, d / f"{name}.json")
            self.assertEqual([p.name for p in marks.sources(d, "rlm", {})[0]], ["r1-rlm.json", "rlm.json"])
            self.assertEqual([p.name for p in marks.sources(d, "rlm", {"repeat_wait": ["rlm"]})[0]], ["rlm.json"])


class OpenSample(unittest.TestCase):
    def test_one_command(self):
        r = subprocess.run([sys.executable, str(ROOT / "olymp2" / "example" / "table.py")], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Операций в зачёте: 15 ", r.stdout)
        self.assertIn("| Б | 13 | 2 | 0 | 15 |", r.stdout)


class FromRunToTable(unittest.TestCase):
    def test_places_and_spread(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "q.json").write_text(js([QUESTION]), encoding="utf-8")
            for d in ("a", "b"):
                (t / d).mkdir()
                for sv in SERVERS:
                    run(sv, VALUES[:2] if sv == "rlm" else VALUES, t / d / f"{sv}.json")
            with mock.patch.object(sys, "argv", ["places.py", str(t / "a"), "--questions", str(t / "q.json")]), mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())):
                places.main()
            got = json.loads((t / "a" / "olymp.json").read_text(encoding="utf-8"))
            self.assertEqual((len(got["ops"]), len(got["ops"][0]["rows"])), (1, 6))
            self.assertEqual({r["server"]: r["ok"] for r in got["ops"][0]["rows"]}["rlm"], 0)
            self.assertEqual(got["ops"][0]["rows"][-1]["server"], "rlm")                       # no right answer: the last place
            self.assertIn("| code-index-mcp |", (t / "a" / "olymp.md").read_text(encoding="utf-8"))
            r = spread.compare(*(spread.rw.load(t / d, t / "q.json") for d in ("a", "b")), {})
            self.assertEqual((r["verdicts"]["changed"], r["only_a"], r["only_b"]), (0, 0, 0))


    def test_conf_without_files(self):
        """a file of --conf that names only the questions: the run files are found by their names, as without --conf"""
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d / "q.json").write_text(js([QUESTION]), encoding="utf-8")
            (d / "conf.json").write_text(js({"questions": "q.json"}), encoding="utf-8")
            for sv in ("regsorm", "edt"):
                run(sv, VALUES, d / f"{sv}.json")
            with mock.patch.object(sys, "argv", ["places.py", t, "--conf", str(d / "conf.json")]), mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO())):
                places.main()
            got = json.loads((d / "olymp.json").read_text(encoding="utf-8"))["ops"][0]["rows"]
            self.assertEqual({r["server"] for r in got}, {"regsorm", "edt"})


class Workspace(unittest.TestCase):
    """which server probe.py starts; env.Server is replaced, it would copy the dump"""

    def start(self, work, **over):
        a = types.SimpleNamespace(**{"server": "regsorm", "variant": None, "version": None, "config": None, "ext": None, **over})
        made = []

        def server(sid, ver, cid):
            made.append((ver, cid, ver in env.manifest("servers", sid)["versions"]))
            return types.SimpleNamespace(home=Path(work), ws=Path(work))
        machine = lambda: {"work": str(work), "configs": {build_index.TAKEN: {"xml": "no-dump"}}}
        # overlay() replaces both functions of the bench: patch puts them back
        with mock.patch.object(env, "machine", machine), mock.patch.object(env, "manifest", env.manifest), mock.patch.object(env, "Server", server):
            try:
                probe.stand_server(a)
            except SystemExit as e:
                return made, str(e)
        return made, ""

    def test_version_of_the_olympiad_without_a_variant(self):
        self.assertEqual(self.start("no-work", version="1.28.0", config="demo"), ([("1.28.0", "demo", True)], ""))

    def test_no_index_no_copy_of_the_dump(self):
        with tempfile.TemporaryDirectory() as t:
            made, told = self.start(t, variant="main")
            self.assertEqual(made, [])
            self.assertIn("no finished index", told)
            ver, cid = build_index.VER_OF["main"]["regsorm"], build_index.CFG["main"]
            home = Path(t) / "homes" / cid / f"regsorm-{ver}"
            home.mkdir(parents=True); (home / "index.done").write_text("{}", encoding="utf-8")
            self.assertEqual(self.start(t, variant="main"), ([(ver, cid, True)], ""))


class External(unittest.TestCase):
    """external reports and data processors, on the open sample and on made-up rows"""
    OBJECTS, NAMES = ROOT / "olymp2" / "example" / "external", {"ПлакатПолива": "ExternalDataProcessor"}
    PATH = "ПлакатПолива/Ext/ObjectModule.bsl"

    def setUp(self):
        saved = [(d, dict(d)) for d in (external.PLACE,)] + [(external.INSIDE, set(external.INSIDE))]

        def back():
            for now, was in saved:
                now.clear(); now.update(was)
        self.addCleanup(back)

    def test_names_and_paths(self):
        self.assertEqual(external.external_names(self.OBJECTS), self.NAMES)
        for p in ("base/DataProcessors/" + self.PATH, "src\\epf\\" + self.PATH.replace("/", "\\"), self.PATH):
            self.assertEqual(external.canon(p, self.NAMES), self.PATH)
        self.assertIsNone(external.canon("CommonModules/ПлакатПолива/Ext/Module.bsl", {"Другая": "ExternalReport"}))
        self.assertEqual(external.outward("Обработка.ПлакатПолива", self.NAMES), "ExternalDataProcessor.ПлакатПолива")

    def test_question_in_the_words_of_the_mcp(self):
        external.use_layout("inside")
        v = {"kind": "ExternalDataProcessor", "name": "ПлакатПолива", "path": self.PATH, "part": "ext"}
        self.assertEqual(external.ask_vars("rlm", v, self.NAMES)["path"], "DataProcessors/" + self.PATH)
        self.assertEqual({external.ask_vars(s, v, self.NAMES)["kind"] for s in ("regsorm", "rlm", "feenlace", "bslan")}, {"DataProcessor"})
        self.assertEqual(v["kind"], "ExternalDataProcessor")                    # the question itself is not changed

    def test_install_is_undone(self):
        for sv in external_run.MCP:
            with self.subTest(sv):
                ways = importlib.import_module(f"adapters_{sv}").ADAPTERS
                before, score = {op: list(x) for op, x in ways.items()}, w.score
                undo = external.install(sv, self.NAMES)
                try:
                    self.assertGreater(sum(map(len, ways.values())), sum(map(len, before.values())))
                    self.assertEqual(w.rel_path("cf/DataProcessors/" + self.PATH), self.PATH)
                finally:
                    undo()
                self.assertEqual(({op: list(x) for op, x in ways.items()}, w.score), (before, score))

    def test_workspace(self):
        base = ROOT / "olymp2" / "example" / "dump" / "base"
        for sv, rel in (("rlm", "cf/DataProcessors"), ("unica", "src/epf")):
            with self.subTest(sv), tempfile.TemporaryDirectory() as t:
                def copied(cmd, **kw):                        # robocopy is Windows only
                    import shutil
                    shutil.copytree(cmd[1], cmd[2])
                    return types.SimpleNamespace(returncode=1)
                with mock.patch.object(external_run.subprocess, "run", copied):
                    ws = external_run.build(sv, base, self.OBJECTS, Path(t))
                    self.assertTrue((ws / rel / self.PATH).is_file())
                    self.assertEqual("EXTERNAL_DATA_PROCESSORS" in "".join(p.read_text(encoding="utf-8") for p in ws.glob("*.yaml")), sv == "unica")
                    self.assertEqual(external_run.build(sv, base, self.OBJECTS, Path(t)), ws)      # the same objects: the folder is taken as it is
                    with self.assertRaises(SystemExit):
                        external_run.build(sv, None or base / "Catalogs", self.OBJECTS, Path(t))

    def rows(self, *verdicts, variant=0, ms=10.0):
        """run number -> rows of one question; None: the call was lost"""
        return {n: [{"server": "bslan", "id": "demo", "op": "O7.1", "class": "callers", "mode": "0", "variant": variant, "ms": ms * n, "raw": None,
                     "verdict": x or "error", "error": None if x else "daemon error: outcome_uncertain"}] for n, x in enumerate(verdicts, 1)}

    def test_every_run_must_be_right(self):
        ok = lambda *v, **kw: external_count.judge("bslan", self.rows(*v), **kw)["demo"][1:]
        self.assertEqual(ok("ok", "ok", "ok"), ("инструмент", 20.0, False))
        self.assertEqual(ok("ok", "missed", "ok")[0], None)
        self.assertEqual(ok("ok"), ("инструмент", 10.0, False))                    # one run is all there is

    def test_lost_call_of_the_busy_run(self):
        ok = lambda *v, **kw: external_count.judge("bslan", self.rows(*v), **kw)["demo"][1:]
        self.assertEqual(ok(None, "ok", "ok", day=1), ("инструмент", 25.0, True))
        self.assertEqual(ok(None, "ok", "ok")[0], None)                            # no busy run named: an ordinary error
        self.assertEqual(ok(None, "ok", day=1)[0], None)                           # one right answer is not enough
        self.assertEqual(ok("ok", None, "ok", day=1)[0], None)                     # lost on an idle machine
        self.assertEqual(ok("missed", "ok", "ok", day=1)[0], None)                 # answered in the daytime, and wrong

    def test_summary(self):
        with tempfile.TemporaryDirectory() as t:
            for n, rows in self.rows(None, "ok", "ok").items():
                (Path(t) / f"bslan-{n}.json").write_text(js(rows), encoding="utf-8")
            d = external_count.count(t, 1)
            self.assertEqual([(x["mcp"], x["runs"], x["ok"], x["asked"], x["without_day"]) for x in d["mcp"]], [("bsl-analyzer", 3, 1, 1, 1)])
            self.assertIn("| bsl-analyzer | 1 из 1 | 1 | 0 | 0 | 25 мс |", external_count.tables(d)[0])
            self.assertIn("| кто вызывает метод | инструмент 1 (25 мс) |", external_count.tables(d)[1])


class CommandLine(unittest.TestCase):
    def test_operations_without_an_adapter_are_named(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "q.json"
            f.write_text(js([QUESTION, *({**QUESTION, "op": x} for x in ("O99.10", "O99.2"))]), encoding="utf-8")
            argv = ["probe.py", "edt", "--url", "http://127.0.0.1:1/mcp", "--project", "Demo", "--questions", str(f), "--out", str(Path(t) / "o.json")]
            for more, want in (([], "no adapter, not asked: O99.2, O99.10\n"), (["--ops", "O2.4"], "")):
                out = io.StringIO()
                with mock.patch.object(sys, "argv", argv + more), mock.patch.object(probe, "HttpClient", mock.MagicMock()), \
                        mock.patch.object(probe, "run_rounds"), contextlib.redirect_stdout(out):
                    probe.main()
                self.assertEqual(out.getvalue(), "1 questions, 1 operations\n" + want)

    def test_processors_of_the_index_come_from_the_variable(self):
        for var, want in ({"OLYMP2_MASK": "F00"}, "F00"), ({}, "3F000"):
            e = {k: v for k, v in os.environ.items() if k != "OLYMP2_MASK"} | var
            r = subprocess.run([sys.executable, str(ROOT / "olymp2" / "build_index.py"), "--variant", "main", "--only", "regsorm", "--dry-run"], env=e,
                               capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f"core mask {want}\n", r.stdout)

    def test_help(self):
        for f in ("probe.py", "places.py", "marks.py", "example/table.py", "spread.py", "build_index.py", "fetch.py", "external_run.py", "external_count.py"):
            r = subprocess.run([sys.executable, str(ROOT / "olymp2" / f), "--help"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((r.returncode, "usage" in r.stdout), (0, True), f + r.stderr)

    def test_folders_come_from_the_settings(self):
        sample = env.load_yaml(ROOT / "olymp2" / "example" / "machine.sample.yaml")
        with mock.patch.object(env, "machine", lambda: copy.deepcopy(sample)), mock.patch.object(env, "manifest", env.manifest):
            build_index.overlay()
            for key, inside in (("xml", "Configuration.xml"), ("ext", "Configuration.xml"), ("external", "ПлакатПолива.xml")):
                self.assertTrue(build_index.dump_dir(key).is_absolute(), key)
                self.assertTrue((build_index.dump_dir(key) / inside).is_file(), key)
            self.assertEqual(build_index.read_extension(build_index.dump_dir("ext"))["name"], "ДатчикиТеплиц")
            self.assertTrue(Path(env.machine()["work"]).is_relative_to(ROOT))
            a = argparse.Namespace(objects=None, main=None, alone=False, work=None)
            external_run.from_settings(a)
            self.assertEqual((a.objects.name, a.main.name, a.work.name), ("external", "base", "external"))
            a = argparse.Namespace(objects=None, main=None, alone=True, work=None)
            external_run.from_settings(a)
            self.assertIsNone(a.main)

    def test_a_missing_line_of_the_settings_is_named(self):
        bare = {"work": "w", "configs": {build_index.TAKEN: {"xml": "x"}}}
        for script, args, word in ((build_index, ["build_index.py", "--variant", "ext"], "the line ext in machine.yaml"),
                                   (probe, ["probe.py", "regsorm", "--variant", "ext", "--questions", "q", "--out", "o"], "the line ext in machine.yaml"),
                                   (external_run, ["external_run.py", "regsorm", "--questions", "q", "--out", "o"], "external в machine.yaml")):
            err, out = (io.TextIOWrapper(io.BytesIO(), encoding="utf-8") for _ in range(2))      # the scripts set the encoding of both
            with mock.patch.object(env, "machine", lambda: copy.deepcopy(bare)), mock.patch.object(env, "manifest", env.manifest), \
                    mock.patch.object(sys, "argv", args), mock.patch.object(sys, "stderr", err), mock.patch.object(sys, "stdout", out), \
                    self.assertRaises(SystemExit) as stop:
                script.main()
            self.assertEqual(stop.exception.code, 2)
            err.flush()
            self.assertIn(word, err.buffer.getvalue().decode("utf-8"))

    def test_versions_are_in_the_repository(self):
        for variant in ("main", "ext"):
            r = subprocess.run([sys.executable, str(ROOT / "olymp2" / "fetch.py"), "--variant", variant, "--list"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual((r.returncode, len(r.stdout.splitlines())), (0, 4), r.stderr)

    def test_probe_needs_a_workspace(self):
        r = subprocess.run([sys.executable, str(ROOT / "olymp2" / "probe.py"), "regsorm", "--questions", "q.json", "--out", "o.json"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
