import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import run

HERE = Path(__file__).resolve().parent


def wire(answer, citations, *, declared=True, finish="stop"):
    return {
        "http_status": 200, "reason": None,
        "body": json.dumps({"choices": [{"finish_reason": finish, "message": {"content": json.dumps(
            {"answerable": declared, "answer": answer, "citations": citations}
        )}}]}),
    }


class SchemaTest(unittest.TestCase):
    def test_schema_only(self):
        legacy, ids = run.make_request("q", [SimpleNamespace(id="x", text="doc")])
        new = run.branched(legacy)
        a = legacy["response_format"]["json_schema"]
        b = new["response_format"]["json_schema"]
        self.assertEqual({k: v for k, v in legacy.items() if k != "response_format"},
                         {k: v for k, v in new.items() if k != "response_format"})
        self.assertNotIn("anyOf", a["schema"])
        yes, no = b["schema"]["anyOf"]
        self.assertIs(yes["properties"]["answerable"]["const"], True)
        self.assertEqual(yes["properties"]["citations"]["items"]["enum"], list(ids))
        self.assertEqual(yes["properties"]["citations"]["minItems"], 1)
        self.assertEqual(no["properties"]["citations"]["maxItems"], 0)
        self.assertEqual(no["properties"]["answer"]["type"], "null")
        for branch in (yes, no):
            self.assertEqual(set(branch["required"]), {"answerable", "answer", "citations"})
            self.assertIs(branch["additionalProperties"], False)

    def test_branch_distinguishes_cross_field_mismatch(self):
        for example in (wire("example", []), wire(None, ["x"]), wire("example", [], declared=False),
                        wire(None, ["x"], declared=False)):
            result = run.observe(example, {"x"})
            self.assertTrue(result["legacy_shape"])
            self.assertFalse(result["branch_shape"])

    def test_wire_constraints_do_not_verify_application_or_answer(self):
        for answer, citations in ((" ", ["x"]), ("right", ["x", "x"])):
            raw = wire(answer, citations)
            self.assertTrue(run.observe(raw, {"x"})["branch_shape"])
            result = run.assess(raw, label=True, aliases=["right"], positives={"doc"},
                                reverse={"x": "doc"}, eligible={"doc"})
            self.assertEqual(result["status"], "invalid_response")
        wrong = run.assess(wire("wrong", ["x"]), label=True, aliases=["right"], positives={"doc"},
                           reverse={"x": "doc"}, eligible={"doc"})
        self.assertEqual(wrong["status"], "answered")
        self.assertTrue(wrong["exact_support_set"])
        self.assertFalse(wrong["positive_fully_verified"])

    def test_finish_and_transport_are_not_withholding(self):
        raw = wire(None, [], declared=False, finish="length")
        self.assertEqual(run.observe(raw, {})["finish"], "length")
        self.assertEqual(run.assess(raw, label=False, aliases=[], positives=set(), reverse={},
                                     eligible=set())["status"], "invalid_response")
        self.assertIsNone(run.observe(dict(http_status=503, body="not json"), {})["finish"])

    def test_frozen_panel_and_offline_receipt(self):
        plans = json.loads((HERE / "plan.json").read_bytes())
        old = json.loads(run.OLD.read_bytes())
        self.assertFalse({p["pair"] for p in plans} & {p["pair"] for p in old})
        self.assertEqual([p["positive_stratum"] for p in plans], [0, 0, 1, 1, 2, 2])
        self.assertEqual([p["positive"] for p in plans], [True, False] * 3)
        self.assertEqual([p["order"][0] for p in plans], ["legacy", "branched"] * 3)
        for plan in plans:
            self.assertNotEqual(*plan["request_sha256"].values())
            self.assertNotIn("question", plan)
        receipt = json.loads((HERE / "recorded.json").read_bytes())
        run.verify_receipt(receipt, plans)
        receipt["rows"][0]["arm"] = "branched"
        with self.assertRaises(ValueError):
            run.verify_receipt(receipt, plans)

    def test_frozen_sources_have_not_changed(self):
        self.assertEqual(run.locked_inputs(), json.loads((HERE / "lock.json").read_bytes()))
