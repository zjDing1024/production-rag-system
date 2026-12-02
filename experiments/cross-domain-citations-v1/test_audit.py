import json
import subprocess
import sys
import unittest
from unittest.mock import Mock

from audit import HERE, ROOT, check, exercise, freeze, plans
from rag_foundation.typed_premises import IntegerContract, evaluate


class AttributionPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.domains = json.loads((HERE / "oracle.json").read_bytes())["domains"]
        cls.rows = plans(cls.domains)

    def grade(self, domain, *, number=None, ids=None, unit=None, abstain=False, patch=None):
        answer = {"answer": number, "unit": unit, "citations": ids, "abstain": abstain}
        if patch is not None:
            answer = patch
        raw = json.dumps({"choices": [{"finish_reason": "stop",
                                      "message": {"content": json.dumps(answer)}}]})
        return evaluate({"http_status": 200, "body": raw}, contract=IntegerContract(**domain["contract"]),
                        expected=domain["expected"], reviewed=domain["reviewed"], packed=domain["records"])

    def test_integer_ranges_are_question_specific_and_not_bools(self):
        for domain in self.domains:
            params = domain["contract"]
            contract = IntegerContract(**params)
            for candidate in (True, False, 1.0, "1", params["lower"] - 1, params["upper"] + 1):
                self.assertFalse(contract.accepts(candidate))
            self.assertTrue(contract.accepts(domain["expected"]))
        self.assertTrue(IntegerContract(**self.domains[1]["contract"]).accepts(304))

    def test_swap_retains_exact_number_and_members_but_never_admits(self):
        for domain in self.domains:
            with self.subTest(domain=domain["id"]):
                gold = domain["reviewed"]
                swapped = dict(zip(gold, reversed(gold.values())))
                result = self.grade(domain, number=domain["expected"], unit=domain["contract"]["unit"],
                                    ids=swapped)
                self.assertTrue(result["integer_exact"])
                self.assertTrue(result["packed_citation_membership"])
                self.assertFalse(result["fully_verified"])
                self.assertEqual(result["status"], "unverified_answer")
                self.assertTrue(self.grade(domain, number=domain["expected"], unit=domain["contract"]["unit"],
                                           ids=gold)["fully_verified"])

    def test_missing_null_and_duplicate_no_fallback(self):
        d = self.domains[0]
        for value in (None, {}, {role: "t6" for role in d["reviewed"]}):
            state = self.grade(d, number=d["expected"], unit=d["contract"]["unit"], ids=value)
            self.assertTrue(state["integer_exact"])
            self.assertEqual(state["status"], "invalid_response")
            self.assertFalse(state["fully_verified"])
        valid = self.grade(d, abstain=True, ids={})
        self.assertEqual(valid["status"], "model_abstention")

    def test_wrong_unit_and_out_of_range_never_admit(self):
        d = self.domains[1]
        wrong_unit = self.grade(d, number=d["expected"], ids=d["reviewed"], unit="px")
        self.assertTrue(wrong_unit["integer_exact"])
        self.assertFalse(wrong_unit["fully_verified"])
        outside = self.grade(d, number=600, ids=d["reviewed"], unit="status_code")
        self.assertTrue(outside["roles_exact"])
        self.assertFalse(outside["fully_verified"])

    def test_six_independent_deletions_keep_other_records_and_stop_before_rank(self):
        for d in self.domains:
            controls = {c["id"]: c for c in d["controls"]}
            for label, cid in zip(("drop-first", "drop-second"), d["reviewed"].values()):
                self.assertEqual(set(controls["eligible"]["record_ids"]) - set(controls[label]["record_ids"]), {cid})
        stopped = [row for row in self.rows if row["control"].startswith("drop-")]
        self.assertEqual(len(stopped), 6)
        for row in stopped:
            self.assertEqual(row["decision"]["ranking_calls"], 0)
            self.assertIsNone(row["deterministic_answer"])

    def test_dispatch_only_one_per_eligible_and_symmetric_enums(self):
        client = Mock(return_value={"http_status": 503, "reason": "fixture", "body": None})
        trials = exercise(self.domains, self.rows, client=client)
        self.assertEqual(client.call_count, 3)
        for d, t in zip(self.domains, trials):
            fields = t["request"]["response_format"]["json_schema"]["schema"]["anyOf"][0]["properties"]
            self.assertEqual(set(fields["citations"]["properties"]), set(d["reviewed"]))
            for entry in fields["citations"]["properties"].values():
                self.assertEqual(entry["enum"], d["enum_order"])
            body = json.loads(t["request"]["messages"][1]["content"])
            self.assertEqual(set(body), {"question", "excerpts"})
            self.assertEqual([i["id"] for i in body["excerpts"]], d["display_order"])
            self.assertTrue(all(set(i) == {"id", "text"} for i in body["excerpts"]))
            self.assertNotIn("tools", t["request"])

    def test_actual_cli_and_exact_recorded_receipt(self):
        raw = subprocess.run([sys.executable, "-B", str(HERE / "audit.py"), "--case", "http-weak-get"],
                             cwd=ROOT, capture_output=True, check=True)
        eligible = next(r for r in json.loads(raw.stdout) if r["control"] == "eligible")
        self.assertEqual(eligible["deterministic_answer"], 304)
        observed = check(freeze(), self.domains, self.rows)
        self.assertEqual((observed["offline_cases"], observed["offline_admitted"]), (12, 3))
        self.assertEqual(observed["live_summary"]["fully_verified"], 0)
