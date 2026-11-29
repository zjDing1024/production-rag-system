import json
import subprocess
import sys
import unittest

from one_source import ARMS, HERE, ROOT, audit, grade, pair, plan, verify_lock


class GoPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((HERE / "oracle.json").read_bytes())
        cls.cases = {case["id"]: case for case in cls.fixture["cases"]}

    def test_actual_cli_reproduces_frozen_plans(self):
        completed = subprocess.run([sys.executable, "-B", str(HERE / "one_source.py"), "--plan"],
                                   cwd=ROOT, check=True, capture_output=True)
        self.assertEqual(completed.stdout, (HERE / "plan.json").read_bytes())
        for cid in ("fallback", "fallback-removed"):
            one = subprocess.run([sys.executable, "-B", str(HERE / "one_source.py"), "--case", cid],
                                 cwd=ROOT, check=True, capture_output=True)
            row, = json.loads(one.stdout)
            self.assertEqual(row["case"], cid)
            self.assertEqual(row["plan"]["reason"], "no_matching_scope" if cid.endswith("removed")
                             else "generator_not_requested")

    def test_negative_is_a_one_record_removal_before_any_ranking(self):
        for name in ("fallback", "handshake"):
            yes, no = (self.cases[key] for key in (name, name + "-removed"))
            self.assertEqual((yes["query"], yes["scope"]), (no["query"], no["scope"]))
            self.assertEqual([c for c in yes["record_ids"] if c != name], no["record_ids"])
            output = plan(no, self.fixture["records"])
            self.assertEqual(output["reason"], "no_matching_scope")
            self.assertIsNone(output["ranking"])
            self.assertEqual(output["context"], [])

    def test_raw_numeric_ground_truth_does_not_rescue_invalid_citation(self):
        gold = self.cases["fallback"]["expected"]
        diag = {"status": "invalid_response", "reason": "citation_cardinality",
                "raw_fields": {"value": gold["value"], "unit": gold["unit"]}, "citations": []}
        checked = grade(gold, diag)
        self.assertTrue(checked["raw_value_matches"])
        self.assertTrue(checked["raw_unit_matches"])
        self.assertFalse(checked["accepted_id_matches"])
        self.assertFalse(checked["accepted_locator_matches"])
        self.assertFalse(checked["exact_pass"])

    def test_actual_pair_receipt_replays_without_inference(self):
        summary = audit(verify_lock())
        for arm in ARMS:
            self.assertEqual(summary[arm], {
                "model_calls": 3, "answered": 3, "invalid_response": 0, "model_abstention": 0,
                "transport_error": 0, "not_run": 2, "citation_cardinality": 0,
                "raw_value_matches": 3, "raw_unit_matches": 3, "accepted_id_matches": 3,
                "accepted_locator_matches": 3, "exact_pass": 3})
        for row in json.loads((HERE / "recorded-live.json").read_bytes())["rows"]:
            case = self.cases[row["case"]]
            if case["expected"] is not None:
                expected = pair(case["query"], row["plan"]["context"])
                self.assertEqual({arm: row["arms"][arm]["request"] for arm in ARMS}, expected)
            else:
                self.assertTrue(all(a["request"] is None and a["wire"] is None for a in row["arms"].values()))
