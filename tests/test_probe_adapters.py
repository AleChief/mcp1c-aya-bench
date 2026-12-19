"""Adapters of the server-only probe: what a reply is scored as. Every case is a scoring mistake made once."""
import json
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import serverprobe as sp          # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import fullprobe                             # noqa: E402

TRUTH = [{"file": "CommonModules/Beta/Ext/Module.bsl", "procedure": "First", "line": 2}]
CALLERS = sp.Question("t", "callers", {"module": "Alpha", "method": "Run"}, TRUTH)


class Client:
    """Returns one prepared text to any call and remembers the arguments."""
    def __init__(self, text):
        self.text, self.args = text, None

    def call(self, tool, args, timeout=0):
        self.args = args
        return SimpleNamespace(text=self.text, is_error=False, timed_out=False, protocol_error="")


def score(kind_id, q, text):
    a = sp.Answer(tool="x")
    sp.ASK[(kind_id, q.kind)](q, "default")[2](q, text, a)
    return a


def rlm_reply(target_exact):
    body = {"callers": [{"file": TRUTH[0]["file"], "caller_name": "First"}], "_meta": {"target_exact": target_exact}, "hint": None}
    return json.dumps({"stdout": sp.RLM_MARK + json.dumps(body)})


class WarnedTest(unittest.TestCase):
    def test_rlm_rows_found_by_the_bare_name_are_marked(self):
        self.assertTrue(score("rlm", CALLERS, rlm_reply(False)).warned)
        self.assertFalse(score("rlm", CALLERS, rlm_reply(True)).warned)

    def test_regsorm_subscriptions_of_a_missing_object(self):
        q = sp.Question("t", "subscriptions", {"object": "NoSuch"}, [])
        rows = [{"name": "S", "event": next(iter(sp.WRITE_EVENTS))}]
        a = score("regsorm", q, json.dumps({"result": {"subscriptions": rows, "complete": False,
                                                       "warnings": ["source_not_found: Document.NoSuch"]}}))
        self.assertTrue(a.warned)
        a = score("regsorm", q, json.dumps({"result": {"subscriptions": rows, "complete": True, "warnings": []}}))
        self.assertFalse(a.warned)
        self.assertEqual(a.items, ["S"])


class QuestionTest(unittest.TestCase):
    def test_feenlace_word_question_is_not_a_substring_search(self):
        _, args, _ = sp.ASK[("feenlace+word", "callers")](CALLERS, "default")
        self.assertEqual(args["mode"], "regex")
        self.assertNotIn("\\u", args["query"])          # Go regexp knows \x{0400}, not \u0400
        rx = re.compile(args["query"].replace("\\x{0400}-\\x{04FF}", "\u0400-\u04ff"))
        for line, hit in (("Alpha.Run();", True), ("\tRUN (1);", True), ("RunAll();", False), ("PreRun();", False),
                          ("\u041f\u0440\u0435Run();", False)):
            self.assertEqual(bool(rx.search(line)), hit, line)

    def test_the_module_is_passed_where_the_tool_takes_it(self):
        for ask_id in ("rlm", "regsorm+glob", "unica+graph"):
            _, args, _ = sp.ASK[(ask_id, "callers")](CALLERS, "default")
            self.assertIn("Alpha", json.dumps(args), ask_id)


class VerdictTest(unittest.TestCase):
    def row(self, cls, **kw):
        return {"class": cls, "vars": {"module": "Alpha", "method": "Run"}, "args": {"q": "Alpha"}, "tool": "t", "error": "", "raw": "",
                "truncated": False, "warned": False, "flags": [], "hint": False, "items": 0, "found": 0, "total": 1, **kw}

    def test_rules(self):
        v = fullprobe.verdict
        self.assertEqual(v(self.row("callers", items=1, found=1)), "ok")
        self.assertEqual(v(self.row("callers", items=3)), "WRONG")
        self.assertEqual(v(self.row("callers", hint=True)), "warned")                      # empty, but explained
        self.assertEqual(v(self.row("callers", items=3, hint=True)), "WRONG")              # rows with a general hint
        self.assertEqual(v(self.row("callers", items=3, flags=["partial: true"])), "warned")
        self.assertEqual(v(self.row("missing.members.near-name", error="Объект 'x' не найден")), "ok")
        self.assertEqual(v(self.row("missing.members.near-name", error="timeout")), "refused")
        self.assertEqual(v(self.row("members", error="Объект 'x' не найден")), "refused")
        self.assertEqual(v(self.row("missing.callers.wrong-module", items=2)), "WRONG")
        self.assertEqual(v(self.row("missing.callers.wrong-module", items=2, args={"q": "Run"})), "no tool")
        # no answer at all must not pass for a right "nothing found"
        for cls in ("callers", "missing.members.near-name"):
            self.assertEqual(v(self.row(cls, raw='{"code":"task_transport_failed","outcome":"retry"}')), "refused")


class SplitCallTest(unittest.TestCase):
    def test_call_over_two_lines(self):
        import tempfile
        from generators import bsl
        with tempfile.TemporaryDirectory() as d:
            for m, t in (("Alpha", "Procedure Run() Export\nEndProcedure\n"),
                         ("Beta", "Procedure A()\n\tAlpha.\n\t\tRun();\nEndProcedure\n\nProcedure B()\n\tAlpha\n\t\t.Run();\nEndProcedure\n"
                                  "\nProcedure C()\n\tGamma.\n\t\tRun();\nEndProcedure\n")):
                p = Path(d) / "CommonModules" / m / "Ext" / "Module.bsl"
                p.parent.mkdir(parents=True)
                p.write_text(t, encoding="utf-8")
            got = [(c["procedure"], c["line"], c["form"]) for c in bsl.callers(Path(d), "Alpha", "Run")]
        self.assertEqual(got, [("A", 3, "qualified"), ("B", 8, "qualified")])


if __name__ == "__main__":
    unittest.main()


class EmbeddedResourceTest(unittest.TestCase):
    def test_text_of_an_embedded_resource_is_the_reply_text(self):
        from bench.mcp_client import _result_from
        msg = {"jsonrpc": "2.0", "id": 2, "result": {"content": [
            {"type": "resource", "resource": {"uri": "embedded://x.md", "mimeType": "text/markdown", "text": "| a |"}}]}}
        self.assertEqual(_result_from(msg, 0.1).text, "| a |")


class EdtCutTest(unittest.TestCase):
    def test_row_limit_reads_as_cut(self):
        from bench.serverprobe import EDT_INCOMPLETE
        self.assertTrue(EDT_INCOMPLETE.search("**Total references found:** at least 5 (the search stopped once the row limit was reached)"))
        self.assertFalse(EDT_INCOMPLETE.search("**Total references found:** 13\n\n**Complete:** yes"))


class EdtMembersTest(unittest.TestCase):
    def test_tabular_sections_are_headings_and_their_tables_are_not_members(self):
        q = sp.Question("t", "members", {"kind": "Catalog", "name": "X"}, ["A1", "Name", "TS"])
        tool, args, score = sp._edt_members(q, "default")
        text = ("### StandardAttributes\n| Name | Synonym |\n|---|---|\n| Code | - |\n"
                "### Attributes\n| Name | Synonym |\n|---|---|\n| A1 | a |\n| Name | b |\n"
                "### Tabular Sections\n#### TS\n| Property | Value |\n| Name | TS |\n| Name | Synonym |\n| Col | c |\n"
                "### Forms\n| Name |\n| ItemForm |\n")
        a = sp.Answer(tool=tool)
        score(q, text, a)
        self.assertEqual((a.found, a.extra), (3, 0))


class RecountTest(unittest.TestCase):
    def test_reference_is_built_from_the_dump(self):
        import tempfile
        import negprobe
        import recount
        callers = "".join(f"Procedure P{i}()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Total();\nEndProcedure\n"
                          for i in range(3))
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in (("CommonModules/Sales/Ext/Module.bsl", "Function Total() Export\nReturn 0;\nEndFunction\n"),
                              ("CommonModules/Other/Ext/Module.bsl", "Function Total() Export\nReturn 1;\nEndFunction\n"),
                              ("Documents/Invoice/Ext/ObjectModule.bsl", callers)):
                f = Path(tmp, rel)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
            rows = recount.reference(Path(tmp))
            with self.assertRaisesRegex(SystemExit, "recount.py"):
                negprobe.load_reference(Path(tmp, "probe", "recount.json"))
        self.assertEqual(json.loads(json.dumps(rows)), [{"module": "Sales", "method": "Total", "namesakes": 2, "forms": {"variable": 3},
                                 "truth": [["Documents/Invoice/Ext/ObjectModule.bsl", f"P{i}"] for i in range(3)]}])


class RegprobeFrozenTest(unittest.TestCase):
    def test_a_missing_frozen_set_stops_the_probe(self):
        import tempfile
        import regprobe
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "frozen" / "erp-we-v1").mkdir(parents=True)
            self.assertEqual(regprobe.frozen_dirs(Path(tmp), ["erp-we-v1"]), [Path(tmp) / "frozen" / "erp-we-v1"])
            with self.assertRaisesRegex(SystemExit, "erp-we-impact-v1"):
                regprobe.frozen_dirs(Path(tmp), ["erp-we-v1", "erp-we-impact-v1"])
