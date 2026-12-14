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

    def test_answer_without_json_is_not_parsed(self):
        sc = check.score({"check": self.SPEC, "truth": self.TRUTH}, "не нашёл")
        self.assertFalse(sc["passed"])
        self.assertFalse(sc["parsed"])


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


if __name__ == "__main__":
    unittest.main()
