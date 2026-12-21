import json
import runpy
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "experiments" / "paper-edition-v1"
RUN = runpy.run_path(str(HERE / "replay.py"))


class PaperEditionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = RUN["run"]()
        cls.rows = cls.result["orders"]["forward"]["cases"]

    def test_frozen_report_and_order(self):
        self.assertEqual(self.result, json.loads((HERE / "report.json").read_text()))
        for order in self.result["orders"].values():
            self.assertEqual(order["exact"], {"figure_only": 5, "edition": 10})

    def test_identical_content_not_identical_artifact(self):
        self.assertEqual(self.rows["tacl-wrong-identity"],
                         {"figure_only": "accept", "edition": "wrong_artifact"})

    def test_missing_is_not_wrong(self):
        self.assertEqual(self.rows["tacl-missing"]["edition"], "missing_target")

    def test_unspecified_only_clarifies_on_variant_facet(self):
        self.assertEqual(self.rows["side-unspecified"]["edition"], "clarify")
        self.assertEqual(self.rows["invariant-unspecified"]["edition"], "accept")

    def test_comparison_requires_both_sources(self):
        self.assertEqual(self.rows["two-editions"]["edition"], "accept")
        self.assertEqual(self.rows["two-editions-one-citation"]["edition"], "wrong_artifact")

    def test_right_edition_wrong_page(self):
        self.assertEqual(self.rows["tacl-wrong-page"],
                         {"figure_only": "accept", "edition": "wrong_locator"})
