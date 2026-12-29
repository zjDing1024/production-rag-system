"""Regression tests for a grader independent of the report under test."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


class IndependentGraderTests(unittest.TestCase):
    def test_persisted_proof_and_scoring_failure_are_distinct(self):
        entry = Path(__file__).resolve().parents[1] / "examples/review_independent_grader.py"
        cases = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", str(entry)], text=True))
        self.assertEqual({name: case["score"] for name, case in cases.items()}, {
            "fresh_release": 1, "empty_no_op": 0, "copied_previous_summary": 0,
            "unchanged_previous_effect": 0, "persisted_wrong_baseline": 0,
            "persisted_paired_drift": 0, "observer_error": None,
        })
