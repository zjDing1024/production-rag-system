import runpy
from pathlib import Path
import unittest

module = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           "experiments/snapshot-scope-v1/replay.py"))


class SnapshotScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = module["run"]()
        cls.rows = {row["case"]: row for row in cls.report["cases"]}

    def test_sqlite_runtime_flags(self):
        self.assertEqual(self.report["oracle"], {
            "0/0": "renamed_parent", "0/1": "parent",
            "1/0": "renamed_parent", "1/1": "renamed_parent"})

    def test_blind_expected_outcomes_and_same_candidate(self):
        projections = {(tuple(r["pack"]), tuple(r["cited"]), r["candidate"])
                       for r in self.rows.values()}
        self.assertEqual(len(projections), 1)
        for name, row in self.rows.items():
            with self.subTest(name=name):
                self.assertEqual(row["snapshot"]["status"], row["expected"])

    def test_equal_page_size_is_not_equal_coverage(self):
        open_ = self.rows["budget"]["snapshot"]
        end = self.rows["out_of_scope"]["snapshot"]
        self.assertEqual(open_["observed_count"], end["observed_count"])
        self.assertEqual(open_["pages"], end["pages"])
        self.assertFalse(open_["enumeration_complete"])
        self.assertTrue(end["enumeration_complete"])

    def test_enumeration_and_review_are_distinct(self):
        row = self.rows["unreviewed"]
        self.assertTrue(row["preflight"]["scope_scan_complete"])
        self.assertTrue(row["snapshot"]["enumeration_complete"])
        self.assertEqual(row["snapshot"]["reviewed_count"], 2)
        self.assertEqual(row["snapshot"]["status"], "unknown")

    def test_actual_conflict_separate_from_coverage(self):
        scope = module["SCOPE"]
        a = module["BASE"][0]
        c = module["DISAGREE"]
        receipt = module["snapshot_receipt"](
            lambda _: (1, (a, c), "p2"), scope, 1, frozenset("abc"), 1)
        self.assertEqual(receipt["status"], "conflict")
        self.assertFalse(receipt["enumeration_complete"])

    def test_wrong_snapshot_never_supplies_witness(self):
        row = self.rows["new_snapshot"]
        self.assertEqual(row["preflight"]["status"], "conflict")
        self.assertEqual(row["snapshot"]["observed_ids"], ["a", "b"])
        self.assertEqual(row["snapshot"]["reason"], "snapshot_changed")
