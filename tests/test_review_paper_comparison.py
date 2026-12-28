from pathlib import Path
import runpy
import sqlite3
from contextlib import closing
import unittest
from unittest.mock import patch


class PaperComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        example = Path(__file__).resolve().parents[1] / "examples/review_paper_comparison.py"
        cls.demo = runpy.run_path(str(example))

    def test_typed_difference_has_ordered_citations_and_one_receipt(self):
        result = self.demo["scenario"]()
        self.assertEqual((result["revision"], result["queued"], result["effects"],
                          result["receipt"], result["model_calls"]), (1, 1, 1, 1, 0))
        publication = result["publication"]
        self.assertEqual(publication["answer"], {
            "value": "1.58", "unit": "breaths/min", "metric": "MAE",
            "operation": "baseline_minus_candidate",
        })
        self.assertEqual([(c["role"], c["locator"]["row"], c["locator"]["column"],
                           c["hundredths"]) for c in publication["citations"]],
                         [("baseline", "No.4-6", "MAE", 297),
                          ("candidate", "No.1-6", "MAE", 139)])
        self.assertTrue(all(c["source"] == self.demo["TABLE1"] and
                            c["locator"]["printed_page"] == 10
                            for c in publication["citations"]))

    def test_wrong_scope_metric_unit_and_missing_cell_never_stage(self):
        rows = self.demo["REVIEWED"]
        cases = [
            ({"operand_rows": ("No.1-3", "No.1-6")}, "operand_role_mismatch"),
            ({"operand_rows": ("No.1-6", "No.4-6")}, "operand_role_mismatch"),
            ({"metric": "RMSE"}, "metric_mismatch"),
            ({"unit": "%"}, "output_unit_mismatch"),
            ({"rows": rows[1:]}, "baseline:no_matching_scope"),
            ({"rows": rows[:1] + rows[2:]}, "candidate:no_matching_scope"),
            ({"rows": rows + (("f", *rows[0][1:]),)}, "baseline:ambiguous_cell"),
        ]
        for kwargs, reason in cases:
            with self.subTest(reason=reason), patch.object(self.demo["outbox"], "stage") as stage:
                result = self.demo["scenario"](**kwargs)
                stage.assert_not_called()
                self.assertEqual((result["reason"], result["publication"], result["queued"],
                                  result["effects"], result["receipt"]), (reason, None, 0, 0, None))

    def test_late_wal_revision_cannot_release_old_pair(self):
        agent = self.demo["ComparisonCatalog"]
        observe = agent._observe_head

        def remove_candidate(reader, trace, phase):
            if trace["attempt"] == 1 and phase == "after_candidate":
                with closing(sqlite3.connect(reader._uri.replace("?mode=ro", "?mode=rw"),
                                             uri=True)) as writer, writer:
                    writer.execute("DELETE FROM cells WHERE id='b'")
                    writer.execute("UPDATE catalog_head SET revision=2, expected_rows=4")
            return observe(reader, trace, phase)

        with patch.object(agent, "_observe_head", remove_candidate), \
                patch.object(self.demo["outbox"], "stage") as stage:
            result = self.demo["scenario"]()
            stage.assert_not_called()
        self.assertEqual(result["observed_revisions"], [1, 2])
        self.assertEqual((result["reason"], result["revision"], result["publication"],
                          result["queued"], result["effects"], result["receipt"]),
                         ("candidate:no_matching_scope", None, None, 0, 0, None))
