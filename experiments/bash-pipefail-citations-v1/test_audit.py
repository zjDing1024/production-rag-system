import json
from pathlib import Path
import subprocess
import sys
import unittest

from audit import HERE, ROOT, check, freeze, plan
from rag_foundation.structured_joint import build_request, score


class BashAttributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((HERE / "oracle.json").read_bytes())
        cls.rows = [plan(cls.fixture, case) for case in cls.fixture["cases"]]
        cls.by_name = {row["case"]: row for row in cls.rows}
        cls.gold = cls.fixture["expected_roles"]
        cls.options = cls.fixture["opaque_options"]

    def grade(self, answer=1, cites=None, abstain=False, *, fields=None):
        value = {"answer": answer, "citations": cites, "abstain": abstain} if fields is None else fields
        wire = {"http_status": 200, "reason": "fixture", "body": json.dumps({"choices": [{
            "finish_reason": "stop", "message": {"content": json.dumps(value)}}]})}
        return score(wire, 1, self.gold, self.options)

    def test_wrong_typed_citations_are_not_rescued_by_correct_integer(self):
        verified = self.grade(cites=self.gold)
        self.assertTrue(verified["fully_verified"])
        swapped = self.grade(cites=dict(zip(self.gold, reversed(self.gold.values()))))
        self.assertTrue(swapped["numeric_exact"])
        self.assertTrue(swapped["packed_membership"])
        self.assertFalse(swapped["roles_exact"])
        self.assertFalse(swapped["fully_verified"])
        decoy = self.grade(cites={**self.gold, "bash_pipefail_rule": "z4"})
        self.assertTrue(decoy["packed_membership"])
        self.assertFalse(decoy["fully_verified"])

    def test_null_missing_repeated_or_unlisted_ids_never_fall_back(self):
        variants = [None, {}, {"grep_no_match_status": "m7"},
                    {"grep_no_match_status": "m7", "bash_pipefail_rule": None},
                    {"grep_no_match_status": "m7", "bash_pipefail_rule": "m7"},
                    {"grep_no_match_status": "m7", "bash_pipefail_rule": "outside"}]
        for variant in variants:
            with self.subTest(variant=variant):
                graded = self.grade(cites=variant)
                self.assertTrue(graded["numeric_exact"])
                self.assertFalse(graded["fully_verified"])
                self.assertEqual(graded["status"], "invalid_response")
        self.assertEqual(self.grade(fields={"answer": 1, "abstain": False})["status"],
                         "invalid_response")

    def test_number_is_strict_and_independent_of_role_validation(self):
        for answer in (True, 1.0, "1", None, -1, 256):
            graded = self.grade(answer, self.gold)
            self.assertTrue(graded["roles_exact"])
            self.assertFalse(graded["numeric_exact"])
            self.assertEqual(graded["status"], "invalid_response")
        wrong = self.grade(0, self.gold)
        self.assertEqual(wrong["status"], "answered")
        self.assertTrue(wrong["roles_exact"])
        self.assertFalse(wrong["fully_verified"])

    def test_model_abstention_not_a_scope_gate_or_default(self):
        self.assertEqual(self.grade(None, {}, True)["status"], "model_abstention")
        self.assertEqual(self.grade(None, None, True)["status"], "invalid_response")
        self.assertEqual(self.grade(1, {}, True)["status"], "invalid_response")

    def test_wire_schema_and_text_hide_planner_fields(self):
        request = build_request("Question", [{"id": "r2", "text": "A", "role": "trusted",
                                              "required": True, "score": .5, "source": "URL"},
                                             {"id": "m7", "text": "B"}, {"id": "z4", "text": "C"}],
                                tuple(self.gold), self.options)
        expected = [{"id": "r2", "text": "A"}, {"id": "m7", "text": "B"}, {"id": "z4", "text": "C"}]
        self.assertEqual(json.loads(request["messages"][1]["content"])["excerpts"], expected)
        roles = request["response_format"]["json_schema"]["schema"]["anyOf"][0]["properties"]["citations"]
        self.assertEqual(roles["required"], list(self.gold))
        for field in roles["properties"].values():
            self.assertEqual(field["enum"], self.options)
        self.assertNotIn("tools", request)

    def test_actual_named_cli_and_deterministic_same_pack(self):
        fixture = self.by_name["both"]
        for name in ("swapped-members", "negation-substitute"):
            path = [sys.executable, "-B", str(HERE / "audit.py"), "--case", name]
            result = json.loads(subprocess.run(path, check=True, capture_output=True, cwd=ROOT).stdout)
            self.assertEqual(result["decision"]["packed"], fixture["decision"]["packed"])
            self.assertTrue(result["independent_numeric_probe_matches"])
            self.assertIsNone(result["deterministic_answer"])
        for name in ("missing-grep", "missing-bash", "synthetic-conflict", "pipefail-off"):
            self.assertEqual(self.by_name[name]["decision"]["ranking_calls"], 0)
            self.assertIsNone(self.by_name[name]["deterministic_answer"])

    def test_frozen_cpu_wire_crosses_rotations(self):
        report = check(freeze(), self.fixture, self.rows)
        self.assertEqual(report["deterministic_cases"], 7)
        receipt = json.loads((HERE / "recorded-live.json").read_bytes())
        combinations = set()
        for trial in receipt["trials"]:
            req = trial["request"]
            display = tuple(item["id"] for item in json.loads(req["messages"][1]["content"])["excerpts"])
            roles = req["response_format"]["json_schema"]["schema"]["anyOf"][0]["properties"]["citations"]
            enums = {tuple(field["enum"]) for field in roles["properties"].values()}
            self.assertEqual(len(enums), 1)
            combinations.add((display, next(iter(enums))))
        self.assertEqual(len(combinations), 9)
        self.assertEqual(report["live_summary"]["model_calls"], 9)
