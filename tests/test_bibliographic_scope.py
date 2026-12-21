import json
import runpy
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments" / "bibliographic-scope-v1"
RUN = runpy.run_path(str(EXPERIMENT / "replay.py"))


class BibliographicScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = RUN["run"]()

    def result(self, name):
        return self.report["orders"]["forward"]["cases"][name]["scoped"]

    def test_exact_contract_in_both_orders(self):
        frozen = json.loads((EXPERIMENT / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(self.report, frozen)
        self.assertEqual(self.report["case_count"], 10)
        for order in self.report["orders"].values():
            self.assertEqual(order["exact"]["scoped"], 10)

    def test_same_title_is_not_same_date_role(self):
        self.assertEqual(self.result("preface")["years"], [1590])
        self.assertEqual(self.result("blocks")["years"], [1672])
        self.assertEqual(self.result("ambiguous-date")["status"], "clarify")

    def test_unknown_from_source_is_not_a_missing_witness(self):
        self.assertEqual(self.result("unknown-impression")["citations"], ["K3"])
        self.assertEqual(self.result("unknown-impression")["status"], "source_unknown")
        self.assertEqual(self.result("missing-impression")["status"], "missing")
        self.assertEqual(self.result("lost-unknown")["status"], "incomplete")

    def test_work_level_disagreement_and_dropped_witness(self):
        self.assertEqual(self.result("disagreement")["years"], [1593, 1596])
        self.assertEqual(self.result("disagreement")["citations"], ["J2", "N2"])
        self.assertEqual(self.result("lost-contrary")["years"], [])
        self.assertEqual(self.result("lost-contrary")["status"], "incomplete")

    def test_an_unrelated_title_does_not_fill_a_gap(self):
        scope = {"title": "本草纲目", "holding": "copy", "role": "impression"}
        wrong = dict(scope, title="another work", id="X", year=1672)
        self.assertEqual(RUN["scoped"](scope, [wrong], {})["status"], "missing")
