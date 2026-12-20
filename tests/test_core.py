"""Checks that need neither 1C nor a model: transcript parsing, answer scoring, manifests, leak rules.

    python -m unittest discover -s tests
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from bench import agent, check, env, report, run  # noqa: E402
import leak_check  # noqa: E402
import search_guard  # noqa: E402


def transcript(*events: dict) -> list[str]:
    return [json.dumps(e, ensure_ascii=False) for e in events]


INIT_OK = {"type": "system", "subtype": "init", "claude_code_version": "9.9.9",
           "mcp_servers": [{"name": "srv", "status": "connected"}]}
ANSWER = {"type": "result", "result": "ok", "usage": {"output_tokens": 10}}


class TranscriptTest(unittest.TestCase):
    def test_normal_session(self):
        m = agent.parse_transcript(transcript(INIT_OK, ANSWER))
        self.assertTrue(m["finished"])
        self.assertIsNone(m["api_error"])
        self.assertIsNone(m["mcp_not_connected"])
        self.assertIsNone(run._stand_error(m))
        self.assertEqual(m["client_version"], "9.9.9")

    def test_json_from_an_earlier_message_when_the_result_points_above(self):
        said = {"type": "assistant", "message": {"model": "m", "content": [
            {"type": "text", "text": "Found:\n```json\n{\"callers\": [{\"file\": \"f\", \"procedure\": \"p\"}]}\n```"}]}}
        done = {"type": "result", "result": "The list is above.", "usage": {}}
        m = agent.parse_transcript(transcript(INIT_OK, said, done))
        self.assertTrue(m["answer_from_earlier_message"])
        self.assertEqual(check.last_json(m["answer"]), {"callers": [{"file": "f", "procedure": "p"}]})
        own = {"type": "result", "result": "```json\n{\"callers\": []}\n```", "usage": {}}
        m = agent.parse_transcript(transcript(INIT_OK, said, own))   # the final answer's own JSON wins
        self.assertIsNone(m["answer_from_earlier_message"])
        self.assertEqual(check.last_json(m["answer"]), {"callers": []})

    def test_server_not_connected(self):
        init = {"type": "system", "subtype": "init",
                "mcp_servers": [{"name": "a", "status": "connected"}, {"name": "b", "status": "failed"},
                                {"name": "c", "status": "pending"}]}
        m = agent.parse_transcript(transcript(init, ANSWER))
        self.assertEqual(m["mcp_not_connected"], ["b: failed", "c: pending"])
        what, detail, waits = run._stand_error(m)
        self.assertTrue(what.startswith("MCP"))
        self.assertEqual(waits, run.MCP_RETRY_WAITS)

    def test_api_error(self):
        m = agent.parse_transcript(transcript(INIT_OK, {"type": "result", "terminal_reason": "api_error"}))
        self.assertTrue(m["api_error"])
        self.assertEqual(run._stand_error(m)[0], "API error")

    def test_api_error_wins_over_server(self):
        self.assertEqual(run._stand_error({"api_error": "x", "mcp_not_connected": ["a: failed"]})[0], "API error")

    def test_every_answer_is_kept(self):
        m = agent.parse_transcript(transcript(INIT_OK, {"type": "result", "result": "first"},
                                              {"type": "result", "result": "second"}))
        self.assertIn("first", m["answer"])
        self.assertIn("second", m["answer"])

    def test_tool_calls_and_errors(self):
        use = {"type": "assistant", "message": {"model": "m", "content": [
            {"type": "tool_use", "id": "1", "name": "Grep", "input": {"pattern": "x"}},
            {"type": "tool_use", "id": "2", "name": "Grep", "input": {"pattern": "x"}}]}}
        res = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "1", "is_error": True}]}}
        m = agent.parse_transcript(transcript(INIT_OK, use, res, ANSWER))
        self.assertEqual(m["tool_calls"], 2)
        self.assertEqual(m["tool_errors"], 1)
        self.assertEqual(m["max_identical_calls"], 2)


class CheckTest(unittest.TestCase):
    SPEC = {"type": "set", "field": "callers", "key": ["file", "procedure"], "pass": {"recall": 0.9, "precision": 0.9}}
    TRUTH = [{"file": "CommonModules/М/Ext/Module.bsl", "procedure": "А"},
             {"file": "CommonModules/М/Ext/Module.bsl", "procedure": "Б"}]

    def answer(self, items) -> str:
        return "Искал так.\n```json\n" + json.dumps({"callers": items}, ensure_ascii=False) + "\n```"

    def test_exact_answer_passes(self):
        sc = check.score({"check": self.SPEC, "truth": self.TRUTH}, self.answer(self.TRUTH))
        self.assertTrue(sc["passed"])
        self.assertEqual((sc["recall"], sc["precision"]), (1.0, 1.0))

    def test_paths_and_case_are_normalized(self):
        got = [{"file": ".\\commonmodules\\М\\Ext\\Module.bsl", "procedure": "а"},
               {"file": "CommonModules/М/Ext/Module.bsl", "procedure": "Б "}]
        self.assertTrue(check.score({"check": self.SPEC, "truth": self.TRUTH}, self.answer(got))["passed"])

    def test_edt_paths_match_the_xml_layout(self):
        got = [{"file": "src/CommonModules/М/Module.bsl", "procedure": "А"},
               {"file": "src\\CommonModules\\М\\Module.bsl", "procedure": "Б"}]
        self.assertTrue(check.score({"check": self.SPEC, "truth": self.TRUTH}, self.answer(got))["passed"])
        self.assertEqual(check.norm_path("src/Documents/Д/Forms/Ф/Module.bsl"),
                         check.norm_path("Documents/Д/Forms/Ф/Ext/Form/Module.bsl"))

    def test_missing_item_fails(self):
        sc = check.score({"check": self.SPEC, "truth": self.TRUTH}, self.answer(self.TRUTH[:1]))
        self.assertFalse(sc["passed"])
        self.assertEqual(sc["recall"], 0.5)

    def test_last_json_block_counts(self):
        text = self.answer([]) + "\nИсправляю:\n" + self.answer(self.TRUTH)
        self.assertTrue(check.score({"check": self.SPEC, "truth": self.TRUTH}, text)["passed"])

    def test_json_after_a_query_block_with_braces(self):
        text = ("Запрос:\n```bsl\nВЫБРАТЬ Т.Поле ИЗ Таблица КАК Т {ГДЕ Т.Поле}\n```\nОтвет:\n```json\n"
                + json.dumps({"callers": [{"file": "f", "procedure": "p"}]}) + "\n```\n")
        self.assertEqual(check.last_json(text), {"callers": [{"file": "f", "procedure": "p"}]})

    def test_json_after_braces_in_prose(self):
        text = "Ответ {см. ниже}:\n" + json.dumps({"callers": []}) + "\nГотово."
        self.assertEqual(check.last_json(text), {"callers": []})

    def test_answer_without_json_is_not_parsed(self):
        sc = check.score({"check": self.SPEC, "truth": self.TRUTH}, "не нашёл")
        self.assertFalse(sc["passed"])
        self.assertFalse(sc["parsed"])


class CallSitesTest(unittest.TestCase):
    def test_method_without_parameters_left_unchanged_fails_without_error(self):
        # a method with no parameters that the agent did not change: empty signature and empty argument lists
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            mod = ws / "CommonModules" / "Areas" / "Ext"
            mod.mkdir(parents=True)
            (mod / "Module.bsl").write_text("Procedure SignOut() Export\r\nEndProcedure\r\n", encoding="utf-8-sig")
            caller = ws / "CommonModules" / "Jobs" / "Ext"
            caller.mkdir(parents=True)
            (caller / "Module.bsl").write_text("Procedure Run() Export\r\n\tAreas.SignOut();\r\nEndProcedure\r\n",
                                               encoding="utf-8-sig")
            subprocess.run(["git", "init", "-q", str(ws)], check=True)
            inst = {"item": {"module": "Areas", "method": "SignOut"}, "vars": {"param": "Area"},
                    "truth": [{"file": "CommonModules/Jobs/Ext/Module.bsl", "procedure": "Run", "form": "direct"}],
                    "check": {}}
            r = check.check_call_sites(inst, ws)
            self.assertFalse(r["passed"])
            self.assertFalse(r["signature_ok"])


class ManifestTest(unittest.TestCase):
    def test_suites_point_to_existing_toolsets_and_versions(self):
        for path in sorted((ROOT / "suites").glob("*.yaml")):
            suite = env.load_yaml(path)
            for ts in run.expand_suite(suite):
                with self.subTest(suite=path.name, slot=run.slot_name(ts)):
                    tset = env.manifest("toolsets", ts["toolset"])
                    self.assertTrue(tset, f"toolsets/{ts['toolset']}.yaml")
                    for sid in tset.get("servers") or []:
                        self.assertIn(ts["version"], env.manifest("servers", sid)["versions"])
                    if tset.get("skillset"):
                        self.assertTrue(env.manifest("skillsets", ts["version"]))

    def test_released_servers_are_pinned(self):
        for path in sorted((ROOT / "servers").glob("*/server.yaml")):
            for ver, v in env.load_yaml(path)["versions"].items():
                with self.subTest(server=path.parent.name, version=ver):
                    if v.get("url"):
                        self.assertRegex(v.get("sha256", ""), r"^[0-9a-f]{64}$")
                    if v.get("git"):
                        self.assertRegex(v["git"].get("commit", ""), r"^[0-9a-f]{40}$")

    def test_go_builds_from_source_are_pinned_reproducibly(self):
        # the sha256 of a Go build holds on another machine only without local paths and VCS stamps, on one toolchain
        for path in sorted((ROOT / "servers").glob("*/server.yaml")):
            for ver, v in env.load_yaml(path)["versions"].items():
                g = v.get("git") or {}
                if g.get("build", [])[:2] != ["go", "build"]:
                    continue
                with self.subTest(server=path.parent.name, version=ver):
                    self.assertRegex(v.get("sha256", ""), r"^[0-9a-f]{64}$")
                    self.assertIn("-trimpath", g["build"])
                    self.assertIn("-buildvcs=false", g["build"])
                    self.assertRegex((g.get("env") or {}).get("GOTOOLCHAIN", ""), r"^go\d+\.\d+\.\d+$")

    def test_tasks_have_prompt_truth_check_budget(self):
        for path in sorted((ROOT / "tasks").glob("*/*/task.yaml")):
            t = env.load_yaml(path)
            with self.subTest(task=t.get("id")):
                for key in ("id", "block", "prompt", "check", "budget"):
                    self.assertIn(key, t)


class ReportTest(unittest.TestCase):
    def test_superseded_runs_are_left_out(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            for rel in ("s1/sonnet/slot-a/task-1/run1", "s1/_superseded/cold/slot-a/run1"):
                d = Path(tmp, rel)
                d.mkdir(parents=True)
                (d / "score.json").write_text(json.dumps({"task": "task-1", "passed": True}), encoding="utf-8")
            with mock.patch.object(env, "machine", return_value={"results": tmp}):
                rows = report.load("s1")
        self.assertEqual([r["slot"] for r in rows], ["slot-a"])
        self.assertEqual(rows[0]["model"], "sonnet")


class QueryGeneratorTest(unittest.TestCase):
    def test_english_query_module_is_a_candidate(self):
        import tempfile
        from generators import queries
        bsl_text = ("Function ActiveItems() Export\r\n"
                    "\tQuery = New Query;\r\n"
                    "\tQuery.Text = \"SELECT\r\n"
                    "\t|\tItems.Ref AS Ref\r\n"
                    "\t|FROM\r\n"
                    "\t|\tCatalog.Items AS Items\";\r\n"
                    "\tReturn Query.Execute().Unload();\r\n"
                    "EndFunction\r\n")
        with tempfile.TemporaryDirectory() as tmp:
            mod = Path(tmp, "CommonModules", "ItemsServer", "Ext", "Module.bsl")
            mod.parent.mkdir(parents=True)
            mod.write_bytes(("\ufeff" + bsl_text).encode("utf-8"))
            found = queries.candidates(Path(tmp))
        self.assertEqual([c["procedure"] for c in found], ["ActiveItems"])


class EnglishConfigTest(unittest.TestCase):
    def test_english_full_names_map_to_the_generator_form(self):
        from generators import metadata
        self.assertEqual(metadata.ru_full_name("Catalog.Products"), "Справочник.Products")
        self.assertEqual(metadata.ru_full_name("InformationRegister.Prices.SliceLast"), "РегистрСведений.Prices.СрезПоследних")
        self.assertEqual(metadata.ru_full_name("Справочник.Валюты"), "Справочник.Валюты")
        self.assertEqual(metadata.ru_full_name("Null"), "Null")

    def test_english_factory_call_is_a_caller(self):
        import tempfile
        from generators import bsl
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in (("CommonModules/Sales/Ext/Module.bsl", "Function Total() Export\nReturn 0;\nEndFunction\n"),
                              ("Documents/Invoice/Ext/ObjectModule.bsl",
                               "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Total();\nEndProcedure\n")):
                f = Path(tmp, rel)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
            found = bsl.callers(Path(tmp), "Sales", "Total")
        self.assertEqual([(c["procedure"], c["form"]) for c in found], [("Posting", "variable")])

    def test_definition_task_picks_the_single_export_with_namesakes(self):
        import tempfile
        from generators import bsl

        def module(path, text):
            p = Path(tmp, path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")

        with tempfile.TemporaryDirectory() as tmp:
            module("CommonModules/PricingServer/Ext/Module.bsl",
                   "Function CalculateDiscount(Amount) Export\nReturn 0;\nEndFunction\n")
            module("Documents/SalesInvoice/Ext/ObjectModule.bsl",
                   "Procedure CalculateDiscount()\nEndProcedure\n")
            found = bsl.pick_definitions(Path(tmp), count=1, seed=1)
        self.assertEqual(found, [{"name": "calculatediscount", "file": "CommonModules/PricingServer/Ext/Module.bsl",
                                  "procedure": "CalculateDiscount"}])

    def test_bare_name_in_own_module_is_a_string_reference(self):
        # Methods.Insert("Refresh") registers the method for a call as arbitrary code; the same bare string in
        # another module names nothing of this module and stays out
        import tempfile
        from generators import bsl
        with tempfile.TemporaryDirectory() as tmp:
            for rel, text in (
                    ("CommonModules/Sales/Ext/Module.bsl",
                     "Procedure Refresh() Export\nEndProcedure\n"
                     "Procedure OnDefineMethods(Methods) Export\n\tMethods.Insert(\"Refresh\");\nEndProcedure\n"),
                    ("Documents/Invoice/Ext/ObjectModule.bsl",
                     "Procedure Posting()\n\tRun(\"Sales.Refresh\");\n\tKeys.Insert(\"Refresh\");\nEndProcedure\n")):
                f = Path(tmp, rel)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(text, encoding="utf-8")
            full = bsl.string_refs(Path(tmp), "Sales", "Refresh")
            qualified = bsl.string_refs(Path(tmp), "Sales", "Refresh", bare=False)
        self.assertEqual(sorted(c["procedure"] for c in full), ["OnDefineMethods", "Posting"])
        self.assertEqual([c["procedure"] for c in qualified], ["Posting"])


class ImpactCheckTest(unittest.TestCase):
    """impact.add-parameter: every call of the truth must fill the new last parameter."""

    BEFORE = {
        "CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order) Export\n\tReturn 0;\nEndFunction\n",
        "Documents/Invoice/Ext/ObjectModule.bsl": "Procedure Posting()\n\tSales.Total(Ref);\nEndProcedure\n",
        "Documents/Act/Ext/ObjectModule.bsl":
            "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Total(\n\t\tRef);\nEndProcedure\n",
        "Documents/Order/Ext/ObjectModule.bsl": "Procedure Posting()\n\tPurchases.Total(Ref);\nEndProcedure\n",
    }
    MORE = {
        "DataProcessors/Sync/Ext/ObjectModule.bsl":
            "Procedure Check(Connection)\n\tConnection.Sales.Total(Ref);\nEndProcedure\n",
        "Documents/Return/Ext/ObjectModule.bsl":
            "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tRecalc(Module);\nEndProcedure\n"
            "Procedure Recalc(Module)\n\tModule.Total(Ref);\nEndProcedure\n",
    }

    def _score(self, edits: dict, more: bool = False) -> dict:
        import subprocess
        import tempfile
        from generators import bsl
        with tempfile.TemporaryDirectory() as tmp:
            def write(files):
                for rel, text in files.items():
                    f = Path(tmp, rel)
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(text, encoding="utf-8")
            write({**self.BEFORE, **(self.MORE if more else {})})
            for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
                subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=tmp, check=True, capture_output=True)
            truth = bsl.callers(Path(tmp), "Sales", "Total")
            write(edits)
            inst = {"item": {"module": "Sales", "method": "Total"}, "vars": {"param": "CallOptions"}, "truth": truth,
                    "check": {"type": "call-sites"}}
            return check.score(inst, "", tmp)

    def test_module_passed_as_parameter_is_a_call_and_remote_call_is_neutral(self):
        updated = {"CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order, CallOptions) Export\n\tReturn 0;\nEndFunction\n",
                   "Documents/Invoice/Ext/ObjectModule.bsl": "Procedure Posting()\n\tSales.Total(Ref, Undefined);\nEndProcedure\n",
                   "Documents/Act/Ext/ObjectModule.bsl": "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n"
                                                         "\tModule.Total(Ref, Undefined);\nEndProcedure\n"}
        recalc = ("Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tRecalc(Module);\nEndProcedure\n"
                  "Procedure Recalc(Module)\n\tModule.Total(Ref, Undefined);\nEndProcedure\n")
        remote = "Procedure Check(Connection)\n\tConnection.Sales.Total(Ref, Undefined);\nEndProcedure\n"
        missed = self._score(updated, more=True)
        self.assertEqual(missed["missed"], [{"file": "Documents/Return/Ext/ObjectModule.bsl", "procedure": "Recalc",
                                             "form": "variable"}], missed)
        sc = self._score({**updated, "Documents/Return/Ext/ObjectModule.bsl": recalc,
                          "DataProcessors/Sync/Ext/ObjectModule.bsl": remote}, more=True)
        self.assertTrue(sc["passed"], sc)

    def test_all_calls_updated_passes(self):
        sc = self._score({
            "CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order, CallOptions) Export\n\tReturn 0;\nEndFunction\n",
            "Documents/Invoice/Ext/ObjectModule.bsl": "Procedure Posting()\n\tSales.Total(Ref, Undefined);\nEndProcedure\n",
            "Documents/Act/Ext/ObjectModule.bsl":
                "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Total(\n\t\tRef, Undefined);\nEndProcedure\n"})
        self.assertTrue(sc["passed"], sc)
        self.assertEqual(sc["ru_keywords_added"], 0)

    def test_call_through_variable_missed_fails(self):
        sc = self._score({
            "CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order, CallOptions) Export\n\tReturn 0;\nEndFunction\n",
            "Documents/Invoice/Ext/ObjectModule.bsl": "Procedure Posting()\n\tSales.Total(Ref, Неопределено);\nEndProcedure\n"})
        self.assertFalse(sc["passed"])
        self.assertEqual((sc["sites"], sc["sites_ok"], sc["missed_forms"]), (2, 1, {"variable": 1}))
        self.assertEqual(sc["ru_keywords_added"], 1)

    def test_edit_of_a_namesake_call_fails(self):
        good = {
            "CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order, CallOptions) Export\n\tReturn 0;\nEndFunction\n",
            "Documents/Invoice/Ext/ObjectModule.bsl": "Procedure Posting()\n\tSales.Total(Ref, Undefined);\nEndProcedure\n",
            "Documents/Act/Ext/ObjectModule.bsl":
                "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Total(\n\t\tRef, Undefined);\nEndProcedure\n"}
        sc = self._score({**good, "Documents/Order/Ext/ObjectModule.bsl":
                          "Procedure Posting()\n\tPurchases.Total(Ref, Undefined);\nEndProcedure\n"})
        self.assertEqual((sc["passed"], sc["foreign_changed"]), (False, 1), sc)

    def test_default_value_is_not_the_requested_change(self):
        sc = self._score({
            "CommonModules/Sales/Ext/Module.bsl": "Function Total(Val Order, CallOptions = Undefined) Export\n\tReturn 0;\nEndFunction\n"})
        self.assertFalse(sc["signature_ok"])


class CleanupCheckTest(unittest.TestCase):
    """impact.remove-unused: the unused methods go, the one called through a variable stays, nothing else changes."""

    MODULE = ("Function Old1() Export\n\tReturn 1;\nEndFunction\n\nFunction Used() Export\n\tReturn 2;\nEndFunction\n\n"
              "Function Old2() Export\n\tReturn 3;\nEndFunction\n")
    BEFORE = {"CommonModules/Sales/Ext/Module.bsl": MODULE,
              "Documents/Act/Ext/ObjectModule.bsl":
                  "Procedure Posting()\n\tModule = Common.CommonModule(\"Sales\");\n\tModule.Used();\nEndProcedure\n"}

    def _score(self, edits: dict) -> dict:
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            def write(files):
                for rel, text in files.items():
                    f = Path(tmp, rel)
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(text, encoding="utf-8")
            write(self.BEFORE)
            for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
                subprocess.run(["git", "-c", "core.autocrlf=false", *args], cwd=tmp, check=True, capture_output=True)
            write(edits)
            inst = {"item": {"module": "Sales", "remove": ["Old1", "Old2"], "keep": "Used"}, "check": {"type": "cleanup"}}
            return check.score(inst, "", tmp)

    def test_only_the_unused_removed_passes(self):
        sc = self._score({"CommonModules/Sales/Ext/Module.bsl": "Function Used() Export\n\tReturn 2;\nEndFunction\n"})
        self.assertTrue(sc["passed"], sc)

    def test_the_method_called_through_a_variable_removed_fails(self):
        sc = self._score({"CommonModules/Sales/Ext/Module.bsl": "\n"})
        self.assertEqual((sc["passed"], sc["kept_used"], sc["removed_unused"]), (False, False, 2), sc)

    def test_a_caller_edited_fails(self):
        sc = self._score({"CommonModules/Sales/Ext/Module.bsl": "Function Used() Export\n\tReturn 2;\nEndFunction\n",
                          "Documents/Act/Ext/ObjectModule.bsl": "Procedure Posting()\nEndProcedure\n"})
        self.assertEqual((sc["passed"], sc["other_files_changed"]), (False, ["Documents/Act/Ext/ObjectModule.bsl"]), sc)


class SearchGuardTest(unittest.TestCase):
    CWD = str(ROOT / "tests" / "ws")

    def decide(self, tool, **args):
        return search_guard.decide({"tool_name": tool, "tool_input": args, "cwd": self.CWD}, "feenlace")

    def test_search_in_the_workspace_is_sent_to_the_server(self):
        self.assertIn("search_code", self.decide("Grep", pattern="Posting"))
        self.assertIsNotNone(self.decide("Glob", pattern="**/*.bsl", path="CommonModules"))
        self.assertIsNotNone(self.decide("Bash", command="rg -n Posting Documents"))

    def test_reading_a_file_and_other_commands_pass(self):
        self.assertIsNone(self.decide("Read", file_path=str(Path(self.CWD, "CommonModules", "X", "Ext", "Module.bsl"))))
        self.assertIsNone(self.decide("Bash", command="git status"))
        self.assertIsNone(self.decide("Grep", pattern="x", path=str(ROOT / "docs")))


FAKE_SERVER = r"""
import json, sys
calls = 0
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        res = {"result": {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "fake"}}}
    elif m["method"] == "tools/list":
        res = {"result": {"tools": []}}
    else:
        calls += 1
        if calls <= SILENT:
            continue
        res = ({"error": {"code": -32602, "message": "Unknown tool"}} if calls <= FAIL else
               {"result": {"content": [{"type": "text", "text": "ready"}]}})
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": m["id"], **res}) + "\n")
    sys.stdout.flush()
"""


class WarmupTest(unittest.TestCase):
    """The warm-up repeats its call until the server really answers: a JSON-RPC error or no answer is not "ready"."""

    @staticmethod
    def server(fail=0, silent=0, timeout=5.0):
        from types import SimpleNamespace
        code = FAKE_SERVER.replace("SILENT", str(silent)).replace("FAIL", str(fail))
        return SimpleNamespace(id="fake", warmup_spec=lambda: {"tool": "search", "timeout": timeout, "retry_s": 0.05},
                               client_entry=lambda: {"command": [sys.executable, "-c", code], "cwd": None, "env": {}})

    def test_json_rpc_error_is_not_a_ready_server(self):
        with self.assertRaisesRegex(RuntimeError, "never succeeded"):
            run._warmup(self.server(fail=10**9, timeout=1.0))

    def test_no_answer_is_not_a_ready_server(self):
        with self.assertRaisesRegex(RuntimeError, "never succeeded"):
            run._warmup(self.server(silent=10**9, timeout=1.5))

    def test_ready_after_errors(self):
        self.assertLess(run._warmup(self.server(fail=3)), 5)


class InstructionsShimTest(unittest.TestCase):
    def test_route_is_added_to_the_initialize_answer(self):
        import subprocess
        import tempfile
        server = ("import sys, json; m = json.loads(sys.stdin.readline()); "
                  "print(json.dumps({'jsonrpc': '2.0', 'id': m['id'], 'result': {'instructions': 'own'}}), flush=True)")
        with tempfile.TemporaryDirectory() as tmp:
            route = Path(tmp, "route.md")
            route.write_text("Кто вызывает метод — get_callers.", encoding="utf-8")
            out = subprocess.run([sys.executable, str(ROOT / "tools" / "mcp_instructions.py"), str(route), sys.executable, "-c", server],
                                 input=json.dumps({"jsonrpc": "2.0", "id": 7, "method": "initialize"}) + "\n",
                                 capture_output=True, text=True, encoding="utf-8", timeout=30).stdout
        answer = json.loads(out.splitlines()[0])
        self.assertEqual(answer["result"]["instructions"], "Кто вызывает метод — get_callers.\n\nown")


class LeakRulesTest(unittest.TestCase):
    # samples are assembled at run time, so that the leak check of this file itself stays clean
    DRIVE_PATH = "D" + ":/work/bench/"
    MAIL = "someone" + "@" + "example.ru"

    def hits(self, line: str) -> list[str]:
        return leak_check.scan_text("f", line, ["частное имя"])

    def test_local_path_is_found(self):
        self.assertTrue(self.hits("cache: " + self.DRIVE_PATH))

    def test_placeholders_pass(self):
        self.assertFalse(self.hits("bin_cache: C:/bench/bin  xml: C:/dumps/bp  python_com: C:/path/to/python.exe"))

    def test_noreply_passes_and_mail_is_found(self):
        self.assertFalse(self.hits("1+someone@users.noreply.github.com"))
        self.assertTrue(self.hits(self.MAIL))

    def test_private_name_is_reported_by_number(self):
        hits = self.hits("автор: Частное Имя")
        self.assertEqual(hits, ["f:1: private-name #1"])

    def test_embedded_picture_is_skipped_but_text_after_it_is_not(self):
        pic = "<img src=\"data:image/png;base64,AAAA+g+/d/ufLL/7Imn4==\">"
        self.assertFalse(self.hits(pic))
        self.assertTrue(self.hits(pic + " " + self.DRIVE_PATH))


class InterleaveTest(unittest.TestCase):
    def test_every_round_runs_on_every_slot_before_the_next_round(self):
        import random
        from unittest import mock
        started, order = [], []

        class FakeSlot:
            def __init__(self, ts, *a):
                self.name = ts["name"]
                started.append(self.name)

            def stop(self):
                started.append("stop " + self.name)

        def todo(slot, insts):
            return ({"name": slot}, [({"instance": i, "check": {"type": "list"}}, 1, Path(slot) / i) for i in insts])

        plans = [todo("A", ["x", "y"]), todo("B", ["x", "y"]), todo("C", ["y"])]
        with mock.patch.object(run, "_Slot", FakeSlot), \
                mock.patch.object(run, "_session", lambda slot, inst, *a: order.append((inst["instance"], slot.name))):
            run._run_interleaved(plans, "m", {}, "cfg", "55", {"work": "nowhere"}, None, lambda m: None, False,
                                 random.Random(1))
        self.assertEqual(started[:3], ["A", "B", "C"])           # all servers up before the first session
        self.assertEqual(sorted(order), [("x", "A"), ("x", "B"), ("y", "A"), ("y", "B"), ("y", "C")])
        first = order[0][0]
        n = sum(1 for i, _ in order if i == first)
        self.assertTrue(all(i == first for i, _ in order[:n]))   # one round finishes before the next starts
        self.assertEqual(started[3:], ["stop A", "stop B", "stop C"])


class WorkspaceResetTest(unittest.TestCase):
    """An agent's edit never outlives its session: not after a failed check, not after an interrupted series."""

    def test_slot_resets_its_workspace_before_the_first_session(self):
        from unittest import mock
        with mock.patch.object(run, "prepare", return_value=({}, [], Path("ws"))), \
                mock.patch.object(run, "agent_setup", return_value={}), \
                mock.patch.object(env, "manifest", return_value={}), \
                mock.patch.object(env, "config_paths", return_value={"xml": "dump"}), \
                mock.patch.object(env, "reset", return_value=[]) as reset:
            run._Slot({"toolset": "baseline", "version": None}, "cfg", "55", lambda m: None, Path("results"))
        reset.assert_called_once()

    def test_workspace_is_reset_before_the_index_and_the_daemon(self):
        from types import SimpleNamespace
        from unittest import mock
        order = []
        s = SimpleNamespace(id="x", version="1", ws=Path("ws"), src=Path("ws"), m={}, v={}, load_secrets=lambda: [],
                            start_daemon=lambda mask: order.append("daemon"), mcp_entry=lambda: {})
        with mock.patch.object(env, "manifest", return_value={"servers": ["x"]}), \
                mock.patch.object(env, "Server", return_value=s), \
                mock.patch("bench.fetch.verify"), \
                mock.patch.object(env, "config_paths", return_value={"xml": "dump"}), \
                mock.patch.object(env, "reset", side_effect=lambda *a, **k: order.append("reset") or []), \
                mock.patch.object(run, "prepare_workspace", side_effect=lambda *a: order.append("workspace")), \
                mock.patch.object(env, "restore_mtimes", return_value=0), \
                mock.patch.object(run, "ensure_index", side_effect=lambda *a: order.append("index")):
            run.prepare({"toolset": "t", "version": "1"}, "cfg", "55", lambda m: None)
        self.assertEqual(order, ["reset", "workspace", "index", "daemon"])

    def test_write_session_is_reset_when_the_check_fails(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock
        slot = SimpleNamespace(ts={"toolset": "baseline", "version": None}, tset={"builtins": {"read": [], "write": []}},
                               ws=Path("ws"), code=Path("ws"), servers={}, setup={}, live=[], down=0, name="baseline",
                               secrets={}, reset=mock.Mock())
        inst = {"prompt": "p", "budget": {"minutes": 1}, "access": "write", "instance": "i", "task": "t"}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(run.agent, "run_session", return_value={"wall_s": 1}), \
                mock.patch.object(run.check, "score", side_effect=ValueError("check failed")):
            with self.assertRaises(ValueError):
                run._session(slot, inst, 1, Path(tmp), "m", {"model": "m"}, "55", None, lambda m: None)
        slot.reset.assert_called_once()


class WorkspaceCopyTest(unittest.TestCase):
    """The workspace is the copy every session and its reference use: a partial copy must not become one."""

    def run_workspace(self, robocopy_rc, rmtree=None):
        import shutil
        import subprocess
        import tempfile
        from unittest import mock
        real_run = subprocess.run

        def fake_run(cmd, *a, **kw):
            if cmd[0] == "robocopy":
                Path(cmd[2], "Configuration.xml").write_text("<x/>", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, robocopy_rc, b"", b"")
            return real_run(cmd, *a, **kw)

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        ws = Path(tmp, "cfg", "slot")
        (ws / ".git").mkdir(parents=True)    # an earlier attempt that died before the first commit
        with mock.patch.object(env, "machine", return_value={"workspaces": tmp}), \
                mock.patch.object(env, "config_paths", return_value={"xml": str(Path(tmp, "dump"))}), \
                mock.patch.object(env.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(env.shutil, "rmtree", side_effect=rmtree or shutil.rmtree):
            try:
                return env.workspace("cfg", "slot"), ws
            except RuntimeError as e:
                return e, ws

    def test_failed_copy_leaves_no_workspace(self):
        got, ws = self.run_workspace(robocopy_rc=8)
        self.assertIsInstance(got, RuntimeError)
        self.assertFalse(ws.exists())

    def test_half_made_workspace_is_redone_on_python_3_11(self):
        import shutil
        import warnings
        from unittest import mock

        real_rmtree = shutil.rmtree

        def rmtree_311(path, ignore_errors=False, onerror=None):   # 3.11 knows no onexc
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                real_rmtree(path, ignore_errors, onerror)

        with mock.patch.object(env.sys, "version_info", (3, 11, 9)):
            got, ws = self.run_workspace(robocopy_rc=1, rmtree=rmtree_311)
        self.assertEqual(got, ws)
        self.assertTrue((ws / "Configuration.xml").exists())


class SecretsTest(unittest.TestCase):
    """A server's key reaches the processes of its own slot and nothing else."""

    def test_secrets_stay_out_of_the_process_environment(self):
        import os
        from unittest import mock
        s = object.__new__(env.Server)
        s.v = {"env_from": {"BENCH_TEST_KEY": "SOURCE_OF_THE_KEY"}}
        s.m, s.secrets = {"mcp": {"command": ["srv"]}}, {}
        s.fmt = lambda x: x
        with mock.patch.object(env, "secret", return_value="value"):
            self.assertEqual(s.load_secrets(), ["BENCH_TEST_KEY"])
        self.assertNotIn("BENCH_TEST_KEY", os.environ)
        self.assertEqual(s.client_entry()["env"]["BENCH_TEST_KEY"], "value")
        self.assertNotIn("BENCH_TEST_KEY", s.mcp_entry()["env"])     # mcp.json is saved with the results

    def test_only_the_slot_agent_gets_the_slot_secrets(self):
        import tempfile
        from types import SimpleNamespace
        from unittest import mock
        slot = SimpleNamespace(ts={"toolset": "rlm", "version": "1.53.0+llm"}, tset={"builtins": {"read": [], "write": []}},
                               ws=Path("ws"), code=Path("ws"), servers={}, setup={}, live=[], down=0, name="rlm",
                               secrets={"BENCH_TEST_KEY": "value"}, reset=mock.Mock())
        inst = {"prompt": "p", "budget": {"minutes": 1}, "instance": "i", "task": "t", "block": "b", "hard_class": "h"}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(run.agent, "run_session", return_value={"wall_s": 1, "tool_calls": 0,
                                                                          "output_tokens": 0}) as session, \
                mock.patch.object(run.check, "score", return_value={"passed": True}):
            run._session(slot, inst, 1, Path(tmp), "m", {"model": "m"}, "55", None, lambda m: None)
        self.assertEqual(session.call_args.kwargs["extra_env"], {"BENCH_TEST_KEY": "value"})


CLIENT_TREE = r"""
import json, os, subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
open(sys.argv[1], "w").write(str(child.pid))
sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init", "key": os.environ.get("BENCH_TEST_KEY")}), flush=True)
time.sleep(30)
"""


class SessionTimeoutTest(unittest.TestCase):
    def test_budget_ends_the_client_and_what_it_started(self):
        import os
        import signal
        import tempfile
        import time
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            pid_file = Path(tmp, "child.pid")
            cmd = [sys.executable, "-c", CLIENT_TREE, str(pid_file)]
            t0 = time.time()
            with mock.patch.object(agent, "claude_command", return_value=cmd):
                meta = agent.run_session("prompt", "m", {}, [], Path(tmp), Path(tmp, "out"), timeout_s=3,
                                         extra_env={"BENCH_TEST_KEY": "value"})
            took = time.time() - t0
            child = int(pid_file.read_text())
            transcript = Path(tmp, "out", "transcript.jsonl").read_text(encoding="utf-8")
            if os.name == "nt":
                time.sleep(1)
                alive = env._alive(child)
            else:
                alive = False
                try:
                    os.kill(child, signal.SIGKILL)   # no process tree kill there: clean up after the test
                except OSError:
                    pass
        self.assertTrue(meta["timed_out"])
        self.assertLess(took, 20)
        self.assertFalse(alive)
        self.assertIn('"key": "value"', transcript)


if __name__ == "__main__":
    unittest.main()


class EdtLayoutTest(unittest.TestCase):
    def test_edt_module_paths_map_to_the_designer_layout(self):
        from bench.check import edt_to_xml, xml_to_edt
        cases = {"src/CommonModules/Sales/Module.bsl": "CommonModules/Sales/Ext/Module.bsl",
                 "src/Documents/Order/Forms/Item/Module.bsl": "Documents/Order/Forms/Item/Ext/Form/Module.bsl",
                 "src/CommonForms/Main/Module.bsl": "CommonForms/Main/Ext/Form/Module.bsl",
                 "src/Documents/Order/ObjectModule.bsl": "Documents/Order/Ext/ObjectModule.bsl",
                 "src/Catalogs/Goods/Commands/Open/CommandModule.bsl": "Catalogs/Goods/Commands/Open/Ext/CommandModule.bsl",
                 "src/Configuration/ManagedApplicationModule.bsl": "Ext/ManagedApplicationModule.bsl"}
        for edt, xml in cases.items():
            self.assertEqual(edt_to_xml(edt), xml)
        self.assertEqual(xml_to_edt("CommonModules/Sales/Ext/Module.bsl"), "src/CommonModules/Sales/Module.bsl")
