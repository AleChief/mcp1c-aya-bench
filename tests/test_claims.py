"""Places named in an agent's answer checked against the dump (bench/claims.py)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bench import claims  # noqa: E402


def answer(items, field="callers"):
    return "Done.\n```json\n" + json.dumps({field: items}, ensure_ascii=False) + "\n```"


class ClaimsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        for rel, text in {
            "CommonModules/A/Ext/Module.bsl": "Procedure Caller1()\n\tM.Do();\nEndProcedure\n"
                                              "Функция ПроверитьВзаимодействий() Экспорт\nКонецФункции\n",
            "CommonModules/B/Ext/Module.bsl": "Procedure OnlyHere()\nEndProcedure\n",
            "EventSubscriptions/Sub1.xml": "<x/>",
            "Documents/D.xml": "<Attribute><Name>Amount</Name></Attribute>",
        }.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        self.root = str(d)
        claims.dump_files.cache_clear()
        claims._all_procedures.cache_clear()

    def tearDown(self):
        self.tmp.cleanup()

    def test_callers_split_by_what_the_dump_has(self):
        inst = {"check": {"type": "set", "field": "callers", "key": ["file", "procedure"]},
                "truth": [{"file": "CommonModules/A/Ext/Module.bsl", "procedure": "Caller1"}]}
        got = [{"file": "src/CommonModules/A/Module.bsl", "procedure": "caller1"},          # reference, EDT path
               {"file": "CommonModules/A/Ext/Module.bsl", "procedure": "ПроверитьВзаимодействии"},  # typo
               {"file": "CommonModules/A/Ext/Module.bsl", "procedure": "OnlyHere"},         # wrong module
               {"file": "CommonModules/A/Ext/Module.bsl", "procedure": "Invented"},
               {"file": "CommonModules/Z/Ext/Module.bsl", "procedure": "Caller1"}]
        v = claims.verify(inst, answer(got), self.root)
        self.assertEqual({k: v[k] for k in ("truth", "real", "typo", "elsewhere", "no-procedure", "no-file")},
                         {"truth": 1, "real": 0, "typo": 1, "elsewhere": 1, "no-procedure": 1, "no-file": 1})

    def test_subscriptions_and_members(self):
        subs = {"check": {"type": "set", "field": "subscriptions", "key": "name", "truth_key": "subscription"},
                "truth": []}
        v = claims.verify(subs, answer([{"name": "sub1"}, {"name": "Nope"}], "subscriptions"), self.root)
        self.assertEqual((v["real"], v["no-file"]), (1, 1))
        mem = {"check": {"type": "set", "field": "members"}, "truth": [], "item": {"kind": "Document", "name": "D"}}
        v = claims.verify(mem, answer(["Amount", "Ghost"], "members"), self.root)
        self.assertEqual((v["real"], v["no-procedure"]), (1, 1))

    def test_non_list_tasks_and_missing_json(self):
        self.assertIsNone(claims.verify({"check": {"type": "call-sites"}, "truth": []}, "", self.root))
        v = claims.verify({"check": {"type": "set", "field": "callers"}, "truth": []}, "no json", self.root)
        self.assertEqual(v, {"parsed": False})


if __name__ == "__main__":
    unittest.main()
