from pathlib import Path
import runpy
import unittest

replay = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           "experiments/sqlite-wal-scope-v1/replay.py"))


class WalScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {k: {r["strategy"]: r for r in v}
                    for k, v in replay["run"]()["cases"].items()}

    def test_truthful_mixed_and_budget_never_render(self):
        for rows in self.rows.values():
            self.assertEqual(rows["mixed"]["actual_page_revisions"], [1, 2])
            self.assertEqual(rows["budget"]["actual_page_revisions"], [1])
            for k in ("mixed", "budget"):
                self.assertEqual(rows[k]["receipt"]["status"], "unknown")
                self.assertEqual(rows[k]["render_stub_calls"], [])

    def test_pinned_and_fresh_use_different_consistent_snapshots(self):
        for rows in self.rows.values():
            self.assertEqual(rows["pinned"]["actual_page_revisions"], [1, 1])
            self.assertEqual(rows["fresh"]["actual_page_revisions"], [2, 2])
            self.assertEqual(rows["pinned"]["head"], 2)
        self.assertEqual(self.rows["removed_conflict"]["pinned"]["receipt"]["status"], "conflict")
        self.assertEqual(self.rows["added_conflict"]["fresh"]["receipt"]["status"], "conflict")

    def test_relabeling_forges_both_verdicts(self):
        for case, wrong in (("removed_conflict", "consistent"),
                            ("added_conflict", "conflict")):
            broken = self.rows[case]["relabel"]
            self.assertEqual(broken["actual_page_revisions"], [1, 2])
            self.assertTrue(broken["receipt"]["enumeration_complete"])
            self.assertEqual(broken["receipt"]["observed_ids"], ["a", "b", "c"])
            self.assertEqual(broken["receipt"]["status"], wrong)
            self.assertNotEqual(wrong, self.rows[case]["pinned"]["receipt"]["status"])

    def test_as_of_is_not_latest(self):
        self.assertEqual(self.rows["added_conflict"]["pinned"]["outcomes"],
                         {"as_of": "released", "latest": "stale"})
        self.assertEqual(self.rows["removed_conflict"]["fresh"]["outcomes"],
                         {"as_of": "released", "latest": "released"})

    def test_empty_page_has_its_own_revision(self):
        for rows in self.rows.values():
            self.assertEqual(rows["pinned"]["empty_page_revision"], 1)
            self.assertEqual(rows["mixed"]["empty_page_revision"], 2)
            self.assertEqual(rows["mixed"]["empty_page_size"], 0)
