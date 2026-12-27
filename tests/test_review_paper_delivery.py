from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


class PaperDeliveryTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples/review_paper_delivery.py"
        self.demo = runpy.run_path(str(path))

    def test_end_to_end_keeps_metric_unit_and_exact_locator(self):
        report = self.demo["replay"]()
        correct = report["reviewed_table_2"]
        self.assertEqual(correct["answer"], {"value": 329, "value_type": "integer",
                                            "unit": "hundredths_of_breaths_per_minute"})
        self.assertTrue(correct["citation"].endswith(".t002"))
        self.assertEqual((correct["queued"], correct["recipient_effects"], correct["receipt"]),
                         (1, 1, 1))

    def test_same_number_cannot_reach_stage_after_bad_citation(self):
        correct, distractor = self.demo["REVIEWED"]
        with TemporaryDirectory() as directory:
            agent = self.demo["catalog_at"](Path(directory) / "catalog.db",
                                            (correct[:-1] + (distractor[-1],), distractor))
            rejected = agent.answer(self.demo["REQUEST"])
            self.assertEqual(rejected["reason"], "citation_locator_mismatch")
            with patch.object(self.demo["outbox"], "stage") as stage:
                self.assertIsNone(self.demo["deliver_decision"](None, None, rejected))
                stage.assert_not_called()
