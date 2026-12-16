"""A standard-library SQLite oracle behind a frozen retrieval contract."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

EXPERIMENT = Path(__file__).resolve().parents[1] / "experiments/sqlite-full-join-contract-v1"
SCRIPT = EXPERIMENT / "replay.py"


class FullJoinContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        result = subprocess.check_output([sys.executable, "-I", "-S", "-B", str(SCRIPT)])
        cls.data = json.loads(result)
        cls.cases = {row["case"]: row for row in cls.data["cases"]}

    def test_frozen_receipt(self):
        self.assertEqual(self.data, json.loads((EXPERIMENT / "report.json").read_text()))

    def test_sql_left_is_not_full_and_null_is_typed(self):
        self.assertEqual(self.data["oracle"], {
            "full": {"row_count": 1, "rows": [[None]]},
            "left": {"row_count": 0, "rows": []},
        })
        for scenario in ("wrong_string_null", "wrong_bool_count", "wrong_empty_result"):
            with self.subTest(scenario=scenario):
                self.assertEqual(self.cases[scenario]["packed_contract"], "wrong_answer")

    def test_alternatives_work_and_wrong_scope_does_not(self):
        for scenario in ("manual_only", "regression_only", "alternate_cited", "both_cited", "other_operator_uncited"):
            with self.subTest(scenario=scenario):
                self.assertEqual(self.cases[scenario]["packed_contract"], "accept")
        self.assertEqual(self.cases["other_operator_cited"]["packed_contract"], "missing_cited_premise")
        self.assertEqual(self.cases["release_only"]["packed_contract"], "missing_packed_premise")

    def test_conflict_can_be_uncited_and_can_fall_below_budget(self):
        narrow = self.cases["conflict_below_pack"]
        wide = self.cases["same_conflict_at_k3"]
        self.assertEqual(narrow["indexed"], wide["indexed"])
        self.assertEqual(narrow["cited"], wide["cited"])
        self.assertEqual(narrow["pack"], wide["pack"][:2])
        self.assertEqual(wide["pack"][2:], ["conflict_low"])
        self.assertEqual(narrow["packed_contract"], "accept")
        self.assertEqual(wide["packed_contract"], "packed_conflict")
        self.assertEqual(narrow["catalog_contract"], "catalog_conflict")

    def test_policy_error_counts(self):
        self.assertEqual(self.data["summary"], {
            "membership": {"accept": 14, "false_accept": 9, "false_reject": 1},
            "packed_contract": {"accept": 6, "false_accept": 1, "false_reject": 1},
            "catalog_contract": {"accept": 5, "false_accept": 0, "false_reject": 1},
        })
