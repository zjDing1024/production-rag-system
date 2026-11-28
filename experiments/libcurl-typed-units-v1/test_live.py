"""Verify frozen facts, arithmetic/unit policy, and actual recorded request pairing."""
import json
import subprocess
import sys
import unittest

from live import ARMS, HERE, ROOT, check, classify, prepare, verify_lock


class LibcurlExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((HERE / "oracle.json").read_bytes())
        cls.cases = {c["id"]: c for c in cls.fixture["cases"]}
        cls.case = cls.cases["timeout_ms"]
        cls.plan, _ = prepare(cls.case, cls.fixture["records"])

    def score(self, fields, arm="typed", status=200, finish="stop"):
        wire = {"status": status, "reason": "fixture", "body": json.dumps({"choices": [{
            "finish_reason": finish, "message": {"content": json.dumps(fields)},
        }]})}
        return classify(wire, arm, self.plan, self.case["expected"])

    def test_preserve_zero_and_require_native_unit_without_conversion(self):
        result = self.score({"value": 0, "unit": "s", "citations": ["timeout_ms"], "abstain": False})
        self.assertEqual(result["status"], "answer")
        self.assertTrue(result["value_correct"])
        self.assertTrue(result["source_url_correct"])
        self.assertFalse(result["unit_correct"])
        self.assertFalse(result["exact_verified"])
        self.assertTrue(self.score({"value": 0, "unit": "ms", "citations": ["timeout_ms"],
                                    "abstain": False})["exact_verified"])

    def test_free_form_reports_bare_number_without_inferred_unit(self):
        fields = {"answer": "0", "citations": ["timeout_ms"], "abstain": False}
        raw = self.score(fields, "free_form")
        self.assertEqual(raw["status"], "answer_format_error")
        self.assertTrue(raw["value_correct"])
        self.assertIsNone(raw["unit"])
        self.assertFalse(raw["exact_verified"])
        fields["answer"] = "  0 ms  "
        self.assertTrue(self.score(fields, "free_form")["exact_verified"])

    def test_typed_shape_does_not_establish_unique_citation_or_exact_type(self):
        fields = {"value": 0, "unit": "ms", "citations": ["timeout_ms"], "abstain": False}
        for mutation in ({"value": False}, {"value": 0.0}, {"value": "0"}, {"unit": "millisecond"},
                         {"citations": ["timeout"]}, {"citations": ["timeout_ms", "timeout_ms"]}):
            with self.subTest(mutation=mutation):
                self.assertEqual(self.score({**fields, **mutation})["status"], "invalid_response")

    def test_abstention_transport_and_truncated_completion_are_different(self):
        fields = {"value": None, "unit": None, "citations": [], "abstain": True}
        self.assertEqual(self.score(fields)["status"], "model_abstention")
        self.assertEqual(self.score(fields, status=503)["status"], "transport_error")
        self.assertEqual(self.score(fields, finish="length")["status"], "invalid_response")

    def test_negatives_remove_only_target_scope_from_unchanged_question(self):
        for case in self.fixture["cases"]:
            if case["expected"] is not None:
                continue
            cid = case["id"].removesuffix("-removed")
            positive = self.cases[cid]
            self.assertEqual((case["query"], case["scope"]), (positive["query"], positive["scope"]))
            self.assertEqual(case["record_ids"], [i for i in positive["record_ids"] if i != cid])
            self.assertIn(cid.removesuffix("_ms"), case["record_ids"])
            plan, hit = prepare(case, self.fixture["records"])
            self.assertEqual(plan["reason"], "no_matching_scope")
            self.assertIsNone(plan["ranking"])
            self.assertTrue(hit)

    def test_actual_cli_produces_exact_frozen_offline_plan(self):
        run = subprocess.run([sys.executable, "-B", str(HERE / "live.py"), "--plan"],
                             check=True, capture_output=True, cwd=ROOT)
        self.assertEqual(run.stdout, (HERE / "plan.json").read_bytes())
        pins = json.loads((HERE / "source-manifest.json").read_bytes())["sources"]
        for cid, record in self.fixture["records"].items():
            self.assertEqual(record["source"], pins[cid]["source_url"])

    def test_replayed_wire_pairs_share_query_and_evidence(self):
        sums = check(verify_lock())
        self.assertEqual(sums["name_only_unit_correct"], 5)
        self.assertEqual([sums[arm]["model_calls"] for arm in ARMS], [5, 5])
        self.assertEqual([sums[arm]["exact_verified"] for arm in ARMS], [0, 3])
        self.assertEqual([sums[arm]["deterministic_stop"] for arm in ARMS], [2, 2])
        self.assertEqual(sums["free_form"]["answer_format_error"], 5)
        self.assertEqual(sums["typed"]["invalid_response"], 2)
        rows = json.loads((HERE / "recorded-live.json").read_bytes())["rows"]
        for row in rows:
            free, typed = [row["arms"][arm]["request"] for arm in ARMS]
            if free is None:
                self.assertIsNone(typed)
                continue
            outside_treatment = lambda req: {k: v for k, v in req.items()
                                             if k not in ("messages", "response_format")}
            self.assertEqual(outside_treatment(free), outside_treatment(typed))
            self.assertEqual(free["messages"][1:], typed["messages"][1:])
            self.assertTrue(all("s and ms" in arm["messages"][0]["content"] for arm in (free, typed)))
