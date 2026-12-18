"""Server answers without an agent (bench/serverprobe.py): questions from frozen tasks, reply parsing, scoring."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench import serverprobe as sp  # noqa: E402
from bench.mcp_client import CallResult  # noqa: E402


class FakeClient:
    def __init__(self, text: str, is_error: bool = False):
        self.text, self.is_error, self.calls = text, is_error, []

    def call(self, tool, args, timeout=600):
        self.calls.append((tool, args))
        return CallResult(text=self.text, is_error=self.is_error, seconds=0.01)


CALLERS = {"instance": "find-2.callers-namesakes#x", "task": "find-2.callers-namesakes",
           "vars": {"module": "M", "method": "Do"},
           "truth": [{"file": "CommonModules/A/Ext/Module.bsl", "procedure": "P1", "line": 10, "form": "qualified"},
                     {"file": "Documents/D/Forms/F/Ext/Form/Module.bsl", "procedure": "P2", "line": 20,
                      "form": "variable"}]}


class QuestionsTest(unittest.TestCase):
    def test_remove_unused_asks_about_the_method_still_in_use(self):
        inst = {"instance": "impact.remove-unused#y", "task": "impact.remove-unused", "vars": {},
                "item": {"module": "M", "listed": ["A", "B"], "remove": ["A"], "keep": "B"},
                "truth": [{"file": "f", "procedure": "p"}]}
        [q] = sp.questions(inst)
        self.assertEqual((q.kind, q.vars["method"]), ("callers", "B"))

    def test_query_tasks_ask_nothing(self):
        self.assertEqual(sp.questions({"instance": "q#1", "task": "query-2.add-field-via", "vars": {}}), [])


class FeenlaceKeyTest(unittest.TestCase):
    def test_paths_to_keys(self):
        cases = {
            "CommonModules/A/Ext/Module.bsl": "ОбщийМодуль.A.Модуль",
            "Documents/D/Forms/F/Ext/Form/Module.bsl": "Документ.D.Форма.F.МодульФормы",
            "InformationRegisters/R/Ext/ManagerModule.bsl": "РегистрСведений.R.МодульМенеджера",
            "CommonForms/F/Ext/Form/Module.bsl": "ОбщаяФорма.F.МодульФормы",
            "CommonCommands/C/Ext/CommandModule.bsl": "ОбщаяКоманда.C.МодульКоманды",
        }
        for path, key in cases.items():
            self.assertEqual(sp.feenlace_key(path), key, path)


class AskTest(unittest.TestCase):
    def test_code_index_callers_counts_found_and_extra(self):
        reply = {"result": [{"path": "CommonModules/A/Ext/Module.bsl", "caller": "P1"},
                            {"path": "CommonModules/Other/Ext/Module.bsl", "caller": "Q"}]}
        [q] = sp.questions(CALLERS)
        a = sp.ask(FakeClient(json.dumps(reply)), "regsorm", q)
        self.assertEqual((a.found, a.total, a.extra, a.recall), (1, 2, 1, 0.5))
        self.assertEqual(a.missed, [["Documents/D/Forms/F/Ext/Form/Module.bsl", "P2"]])

    def test_a_caller_with_two_call_lines_counts_once(self):
        inst = {**CALLERS, "truth": CALLERS["truth"] + [{**CALLERS["truth"][0], "line": 15}]}
        [q] = sp.questions(inst)
        reply = {"result": [{"path": "CommonModules/A/Ext/Module.bsl", "caller": "P1"}]}
        a = sp.ask(FakeClient(json.dumps(reply)), "regsorm", q)
        self.assertEqual((a.found, a.total), (1, 2))
        text = "### `ОбщийМодуль.A.Модуль` (строка 15)\n"
        a = sp.ask(FakeClient(text), "feenlace", q)
        self.assertEqual((a.found, a.total, a.extra), (1, 2, 0))

    def test_code_index_members_one_level_down(self):
        reply = {"result": {"attributes": {"attributes": [{"name": "Comment"}], "dimensions": [],
                                           "tabular_sections": [{"name": "Rows", "attributes": [{"name": "Cell"}]}]},
                            "counts": {"attributes": 1}}}
        q = sp.Question("i", "members", {"kind": "Document", "name": "D", "spelled": "document d"}, ["Comment", "Rows"])
        a = sp.ask(FakeClient(json.dumps(reply)), "regsorm", q)
        self.assertEqual((a.found, a.extra), (2, 0))

    def test_feenlace_callers_match_by_module_key_and_line(self):
        text = ("## Результаты поиска `Do` (строк с совпадениями: 3)\n\n"
                "### `ОбщийМодуль.A.Модуль` (строка 10)\n```bsl\nM.Do();\n```\n\n"
                "### `Документ.D.Форма.F.МодульФормы` (строка 20)\n```bsl\nVar.Do();\n```\n\n"
                "### `ОбщийМодуль.B.Модуль` (строка 5)\n```bsl\nDo = 1;\n```\n")
        [q] = sp.questions(CALLERS)
        a = sp.ask(FakeClient(text), "feenlace", q)
        self.assertEqual((a.found, a.extra, a.truncated), (2, 1, False))

    def test_feenlace_reports_a_cut_list(self):
        text = "## Результаты поиска `Do` (строк с совпадениями: 900)\n\n### `ОбщийМодуль.A.Модуль` (строка 10)\n"
        [q] = sp.questions(CALLERS)
        self.assertTrue(sp.ask(FakeClient(text), "feenlace", q).truncated)

    def test_no_tool_and_error_have_no_recall(self):
        q = sp.Question("i", "subscriptions", {"object": "D"}, ["S1"])
        self.assertIsNone(sp.ask(FakeClient(""), "feenlace", q).recall)
        a = sp.ask(FakeClient("boom", is_error=True), "regsorm", q)
        self.assertTrue(a.error)
        self.assertIsNone(a.recall)

    def test_unexpected_reply_shape_is_an_error_not_a_zero(self):
        [q] = sp.questions(CALLERS)
        a = sp.ask(FakeClient("not json"), "regsorm", q)
        self.assertTrue(a.error.startswith("unparsed reply"))
        self.assertIsNone(a.recall)

    def test_subscriptions_keep_write_events_only(self):
        reply = {"result": {"complete": True, "subscriptions": [
            {"name": "S1", "event": "ПередЗаписью"}, {"name": "S2", "event": "ОбработкаПроведения"}]}}
        q = sp.Question("i", "subscriptions", {"object": "D"}, ["S1", "S3"])
        a = sp.ask(FakeClient(json.dumps(reply)), "regsorm", q)
        self.assertEqual((a.found, a.extra, a.missed), (1, 0, ["S3"]))


class TableTest(unittest.TestCase):
    def test_total_skips_errors_and_missing_tools(self):
        base = {"server": "regsorm", "version": "1", "kind": "callers", "truncated": False}
        rows = [{**base, "instance": "a", "tool": "t", "error": "", "found": 3, "total": 4, "extra": 2},
                {**base, "instance": "b", "tool": "t", "error": "x", "found": 0, "total": 5, "extra": 0},
                {**base, "instance": "c", "tool": None, "error": "", "found": 0, "total": 2, "extra": 0}]
        t = sp.table(rows)
        self.assertIn("3/4 (+2)", t)
        self.assertIn("3/4 (75 %)", t)
        self.assertIn("ошибка", t)
        self.assertIn("нет инструмента", t)


class ScriptClient:
    """Replies by call: a function of (tool, args) -> text."""
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def call(self, tool, args, timeout=600):
        self.calls.append((tool, args))
        return CallResult(text=self.reply(tool, args), is_error=False, seconds=0.01)


def ci_callers(names, method, limit, hint=None):
    lst = [{"path": f"CommonModules/{n}/Ext/Module.bsl", "caller": "P", "callee": method, "line": 1} for n in names]
    d = {"result": lst[:limit]}
    if len(lst) > limit:
        d.update(truncated=True, total=len(lst), limit=limit)
    if hint and not lst:
        d["hint"] = hint
    return json.dumps(d)


class StabilityTest(unittest.TestCase):
    INST = {"instance": "find.callers#s", "task": "find.callers", "vars": {"module": "M", "method": "Do"},
            "truth": [{"file": f"CommonModules/{n}/Ext/Module.bsl", "procedure": "P", "line": 1} for n in "ABCDE"]}

    def test_stable_server_passes_all_checks(self):
        def reply(tool, args):
            names = list("ABCDE") if args["function_name"] == "Do" else []
            return ci_callers(names, args["function_name"], args["limit"], hint="Символ не найден")
        c = ScriptClient(reply)
        [q] = sp.questions(self.INST)
        a = sp.ask(c, "regsorm", q)
        st = sp.stability(c, "regsorm", q, a)
        self.assertEqual(st, {**st, "repeat": "same", "prefix": "head", "cut_signalled": True, "empty": "hint"})
        self.assertEqual(c.calls[-1][1]["function_name"], sp.NO_SUCH)

    def test_shuffled_repeat_unsignalled_cut_and_bare_zero_are_caught(self):
        n = {"k": 0}

        def reply(tool, args):
            if args["function_name"] != "Do":
                return json.dumps({"result": []})
            n["k"] += 1
            names = list("ABCDE") if n["k"] % 2 else list("EDCBA")
            if args["limit"] < len(names):
                return json.dumps({"result": [{"path": f"CommonModules/{x}/Ext/Module.bsl", "caller": "P"}
                                              for x in "XYZ"]})
            return ci_callers(names, "Do", args["limit"])
        c = ScriptClient(reply)
        [q] = sp.questions(self.INST)
        a = sp.ask(c, "regsorm", q)
        st = sp.stability(c, "regsorm", q, a)
        self.assertEqual((st["repeat"], st["prefix"], st["cut_signalled"], st["empty"]),
                         ("differs", "differs", False, "bare"))

    def test_small_limit_applies_by_the_reference_not_by_the_answer(self):
        # the server finds 2 of the 5 reference callers: the question still counts, marked as an answer shorter
        # than the limit instead of being left out
        def reply(tool, args):
            names = list("AB") if args["function_name"] == "Do" else []
            return ci_callers(names, args["function_name"], args["limit"], hint="Символ не найден")
        c = ScriptClient(reply)
        [q] = sp.questions(self.INST)
        a = sp.ask(c, "regsorm", q)
        st = sp.stability(c, "regsorm", q, a)
        self.assertEqual(st["prefix"], "short")
        self.assertNotIn("cut_signalled", st)

    def test_limit_is_set_inside_rlm_code_and_on_a_unica_node(self):
        code = sp._with_limit("rlm_execute", {"session_id": "s", "code": "find_callers_context('Do', limit=2000)"}, 3)
        self.assertIn("limit=3)", code["code"])
        self.assertEqual(sp._with_limit("unica.view", {"at": "main:CommonModule.M.Method.Do.Caller"}, 3)["limit"], 3)
        self.assertIsNone(sp._with_limit("find_event_subscriptions", {"name": "X"}, 3))

    def test_tables_render(self):
        rows = [{"server": "regsorm", "version": "1", "stability": {"repeat": "same", "empty": "bare"}}]
        t = sp.stability_table(rows)
        self.assertIn("да 1", t)
        self.assertIn("пустой 1", t)
        c = sp.cost_table([{"server": "regsorm", "version": "1", "index": {"seconds": 63.1, "bytes": 2**30},
                            "daemon_s": 4.0, "connect_s": 0.5, "ready_s": 0.5, "first_answer_s": 0.2}])
        self.assertIn("| 63.1 | 1024 |", c)


if __name__ == "__main__":
    unittest.main()


class AddressTest(unittest.TestCase):
    def test_unica_addresses_map_to_dump_paths(self):
        from bench.serverprobe import unica_place, unica_path
        self.assertEqual(unica_place("main:Document.X.Module.Manager.Method.P.Body#L313"),
                         ("Documents/X/Ext/ManagerModule.bsl", "P"))
        self.assertEqual(unica_place("main:CommonModule.M.Method.Q.Body#L5"), ("CommonModules/M/Ext/Module.bsl", "Q"))
        self.assertEqual(unica_path("main:Catalog.C.Form.F.Module"), "Catalogs/C/Forms/F/Ext/Form/Module.bsl")
        self.assertEqual(unica_path("main:CommonForm.F.Module"), "CommonForms/F/Ext/Form/Module.bsl")
        self.assertEqual(unica_path("main:BusinessProcess.B.Module.Object"), "BusinessProcesses/B/Ext/ObjectModule.bsl")
        self.assertIsNone(unica_place("main:Document.X.Module.Manager#L1"))
        self.assertEqual(unica_place("main:DataProcessor.P.ManagerModule.Method.W"),
                         ("DataProcessors/P/Ext/ManagerModule.bsl", "W"))

    def test_unica_replies_in_structured_content_and_offset_pages(self):
        from bench import serverprobe as sp
        from bench.mcp_client import CallResult
        pages = [{"ok": True, "data": {"total": 3, "items": [{"at": "main:CommonModule.A.Method.P"},
                                                             {"at": "main:Catalog.C.Form.F.Module.Form.Method.Q"}]}},
                 {"ok": True, "data": {"total": 3, "items": [{"at": "main:Document.D.Module.Object.Method.R"}]}}]

        class Fake:
            def __init__(self):
                self.calls = []

            def call(self, tool, args, timeout=0):
                self.calls.append(args)
                return CallResult(0.0, text="", structured=pages[1 if args.get("offset") else 0])
        q = sp.Question("i", "callers", {"module": "M", "method": "X"},
                        [{"file": "CommonModules/A/Ext/Module.bsl", "procedure": "P"},
                         {"file": "Catalogs/C/Forms/F/Ext/Form/Module.bsl", "procedure": "Q"},
                         {"file": "Documents/D/Ext/ObjectModule.bsl", "procedure": "R"},
                         {"file": "Documents/D/Ext/ObjectModule.bsl", "procedure": "S"}])
        c = Fake()
        a = sp.ask(c, "unica+graph", q)
        self.assertEqual(c.calls[0], {"at": "main:CommonModule.M.Method.X.Caller"})
        self.assertEqual(c.calls[1]["offset"], 2)
        self.assertEqual((a.found, a.total, a.extra, a.error), (3, 4, 0, ""))

    def test_unica_symbol_hits_become_definitions(self):
        import json as j
        from bench import serverprobe as sp
        q = sp.Question("i", "definition", {"name": "writeinfo"}, [{"file": "CommonModules/A/Ext/Module.bsl",
                                                                    "procedure": "writeinfo"}])
        _, _, score = sp._unica_definition(q, "default")
        a = sp.Answer(tool="unica.search")
        score(q, j.dumps({"data": {"matches": [{"role": "symbol", "hits": [
            {"location": {"metadataPath": "CommonModule.A.Module"}, "symbol": "WriteInfo"},
            {"location": {"metadataPath": "Document.D.Module.Manager"}, "symbol": "WriteInfo"}]}]}}), a)
        self.assertEqual((a.found, a.extra), (1, 1))

    def test_unica_member_name_comes_from_the_address(self):
        import json as j
        from bench import serverprobe as sp
        q = sp.Question("i", "members", {"kind": "Catalog", "name": "C", "spelled": "C"}, ["Code1", "Rows"])
        _, _, score = sp._unica_members(q, "default")
        a = sp.Answer(tool="unica.view")
        score(q, j.dumps({"node": {"ok": True}, "collections": [
            {"data": {"items": [{"at": "main:Catalog.C.Attribute.Code1", "title": "Synonym of the attribute"}]}},
            {"data": {"items": [{"at": "main:Catalog.C.TabularSection.Rows", "title": "Rows synonym"}]}}]}), a)
        self.assertEqual((a.found, a.extra), (2, 0))

    def test_rlm_result_line_and_error(self):
        import json as j
        from bench.serverprobe import _rlm_result, RLM_MARK
        out = {"stdout": "noise\n" + RLM_MARK + j.dumps({"callers": []})}
        self.assertEqual(_rlm_result(j.dumps(out)), {"callers": []})
        self.assertEqual(_rlm_result(j.dumps({"result": j.dumps(out)})), {"callers": []})
        with self.assertRaises(ValueError):
            _rlm_result(j.dumps({"stdout": "", "error": "ValueError: no such object"}))
