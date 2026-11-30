import json
import subprocess
import sys
import unittest

from replay import HERE, ROOT, load_oracle, run_all


class SQLiteAttributionReplayTests(unittest.TestCase):
    def test_all_frozen_outcomes_and_identical_wrong_and_right_packing(self):
        summary = run_all(load_oracle())
        self.assertEqual((summary["admitted"], summary["stopped"], summary["ranking_calls"],
                          summary["model_calls"]), (1, 5, 6, 0))
        rows = {row["case"]: row for row in summary["rows"]}
        good, bad = rows["both"], rows["wrong-packed-premise"]
        self.assertIs(good["answer_can_enable_foreign_keys"], False)
        self.assertIsNone(bad["answer_can_enable_foreign_keys"])
        self.assertEqual(good["decision"]["packed"], bad["decision"]["packed"])
        self.assertEqual(set(good["decision"]["premise_witnesses"]), {"python_mode", "sqlite_effect"})
        self.assertEqual(bad["decision"]["premise_witnesses"], {})

    def test_named_cli_and_receipt(self):
        raw = subprocess.run([sys.executable, "-B", str(HERE / "replay.py"), "--case", "synthetic-conflict"],
                             cwd=ROOT, capture_output=True, check=True)
        conflict = json.loads(raw.stdout)
        self.assertEqual(conflict["decision"]["reason"], "reviewed_value_conflict")
        self.assertIsNone(conflict["answer_can_enable_foreign_keys"])
        self.assertEqual(conflict["decision"]["ranking_calls"], 0)
        subprocess.run([sys.executable, "-B", str(HERE / "replay.py"), "--check"],
                       check=True, cwd=ROOT, capture_output=True)

    def test_true_case_preserves_actual_question_and_synthetic_is_distinct(self):
        oracle = load_oracle()
        mode = next(row for row in oracle["cases"] if row["id"] == "autocommit-true-out-of-scope")
        self.assertIn("autocommit=True", mode["question"])
        self.assertNotIn("autocommit=False", mode["question"])
        source = oracle["records"]["synthetic-conflict"]
        self.assertTrue(source["source"].startswith("synthetic://"))
        self.assertTrue(source["text"].startswith("SYNTHETIC CONTRADICTION"))
