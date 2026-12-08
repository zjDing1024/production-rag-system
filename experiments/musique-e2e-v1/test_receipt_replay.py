"""Exercise receipt projection, evidence boundaries and the public CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import receipt_replay as replay


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.receipt = replay.read_receipt()

    def test_all_eight_dispositions(self):
        report = replay.view(self.receipt)
        self.assertEqual(report["shown_rows"], 8)
        self.assertEqual(report["new_model_calls"], 0)
        self.assertEqual(report["app_status_counts"], {"withheld": 2, "invalid_response": 6})
        self.assertEqual(sum(r["observation"] == "visible_uncited_answer" for r in report["rows"]), 4)

    def test_control_keeps_stages_separate(self):
        rows = replay.view(self.receipt, 2922)["rows"]
        self.assertEqual([r["member_annotations_packed"] for r in rows], [2, 1, 2])
        self.assertEqual([r["alias_diagnostic"] for r in rows],
                         ["no_exact_match", "not_graded", "no_exact_match"])
        self.assertEqual([r["visible_citations"] for r in rows], [False, None, False])
        self.assertTrue(all(r["app_status"] == "invalid_response" for r in rows))

    def test_benchmark_label_is_not_a_disposition(self):
        for case, label, outcome in ((964, "answerable", "withheld"),
                                     (821, "insufficient", "withheld"),
                                     (391, "insufficient", "invalid_response")):
            with self.subTest(case=case):
                row, = replay.view(self.receipt, case)["rows"]
                self.assertEqual((row["benchmark"], row["app_status"]), (label, outcome))
                self.assertEqual(row["member_annotations_packed"], 1)

    def test_alias_pass_does_not_allow_uncited_answer(self):
        # Isolated presentation fixture; the historic receipt is not rescored.
        raw = dict(next(r for r in self.receipt["rows"] if r["ordinal"] == 2922), alias_exact=True)
        row = replay.explain(raw)
        self.assertEqual(row["alias_diagnostic"], "exact_match")
        self.assertEqual(row["app_status"], "invalid_response")
        self.assertEqual(row["accepted_citations"], 0)

    def test_rejects_mutated_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            altered = Path(root) / "recorded.json"
            altered.write_bytes((replay.HERE / "recorded.json").read_bytes() + b" ")
            with self.assertRaisesRegex(ValueError, "frozen"):
                replay.read_receipt(altered)

    def test_cli_from_outside_repo_python_stdlib_only(self):
        with tempfile.TemporaryDirectory() as root:
            args = [sys.executable, "-I", "-S", "-B", str(replay.HERE / "receipt_replay.py")]
            first = subprocess.check_output(args + ["--case", "2922", "--json"], cwd=root)
            second = subprocess.check_output(args + ["--case", "2922", "--json"], cwd=root)
            self.assertEqual(first, second)
            self.assertEqual(json.loads(first)["shown_rows"], 3)
            bad = subprocess.run(args + ["--case", "-1"], cwd=root, capture_output=True, check=False)
            self.assertEqual(bad.returncode, 1)
            self.assertIn(b"no recorded case", bad.stderr)

    def test_text_retains_unobserved_instead_of_no(self):
        report = replay.view(self.receipt, 2922)
        shown = replay.format_text(report)
        self.assertIn("unobserved | unobserved | not_graded", shown)
        self.assertIn("no | no_exact_match | invalid_response", shown)


if __name__ == "__main__":
    unittest.main()
