import json
import unittest

import audit_gate as a


class GateTests(unittest.TestCase):
    def test_no_novel_terms_no_call(self):
        self.assertFalse(a.open_gate([8.0, 1.0], []))
        self.assertFalse(a.open_gate([], []))

    def test_inclusive_cutoff_and_single_hit(self):
        self.assertTrue(a.open_gate([8.0, 4.0], ["extra"]))
        self.assertFalse(a.open_gate([8.0, 4.01], ["extra"]))
        self.assertTrue(a.open_gate([8.0], ["extra"]))

    def test_budget_comparison_permutation_invariance(self):
        ids = range(1, 41)
        selection = a.hash_budget(ids, 5, 0)
        self.assertEqual(selection, a.hash_budget(reversed(ids), 5, 0))
        self.assertEqual(len(selection), 5)
        self.assertFalse(a.hash_budget(ids, 0, 0))
        self.assertLessEqual(selection, set(ids))

    def test_union_ranking_and_pack_separate(self):
        trace = {"ordinal": 0, "positive": True, "gold": [1, 2],
                 "base": [1, 3], "base_pack": [1, 3], "second": [2, 4],
                 "fused": [4, 2], "fused_pack": [4]}
        out = a.stats([trace], {0})
        self.assertEqual([out[k] for k in ("union_support", "fused_support", "support",
                                           "gains", "losses")], [2, 1, 0, 0, 1])

    def test_frozen_receipt_decisions_and_equal_budgets(self):
        r = json.loads((a.HERE / "receipt.json").read_bytes())
        rows = r["rows"]
        self.assertEqual(len(rows), 96)
        self.assertEqual(len({x["ordinal"] for x in rows}), 96)
        self.assertEqual(sum(x["positive"] for x in rows), 48)
        eligible = {x["ordinal"] for x in rows if x["eligible"]}
        gate = {x["ordinal"] for x in rows if x["gate"]}
        for x in rows:
            scores = [float.fromhex(s) for s in x["first_two_scores"]]
            self.assertEqual(x["gate"], a.open_gate(scores, x["eligible"]))
            for arm in ("base", "fused"):
                pack = x[arm + "_pack"]
                self.assertEqual(x[arm][:len(pack)], pack)
            self.assertTrue(set(x["fused"]) <= set(x["base"] + x["second"]))
        for name, ids in r["hash_choices"].items():
            self.assertEqual(len(set(ids)), len(gate))
            self.assertLessEqual(set(ids), eligible)
            self.assertEqual(a.stats(rows, set(ids)), r["summary"][name])
        self.assertEqual(a.stats(rows, gate), r["summary"]["gate"])


if __name__ == "__main__":
    unittest.main()
