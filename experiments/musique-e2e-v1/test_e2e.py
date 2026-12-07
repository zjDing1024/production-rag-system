"""No-download acceptance for frozen redacted CPU receipts."""
import json
import unittest

import run as e


def wire(answerable, answer, cites):
    return {"http_status": 200, "reason": None, "body": json.dumps({"choices": [{
        "finish_reason": "stop", "message": {"content": json.dumps({
            "answerable": answerable, "answer": answer, "citations": cites})}}]})}


def grade(response, label=True):
    return e.assess(response, label=label, aliases=["example"],
                    positives={"p1", "p2"}, reverse={"a": "p1", "b": "p2", "c": "p3"},
                    eligible={"p1", "p2", "p3", "p4"})


class ReceiptTests(unittest.TestCase):
    def test_local_citations_vs_exact_support(self):
        wrong = grade(wire(True, "example", ["a", "c"]))
        self.assertEqual(wrong["status"], "answered")
        self.assertTrue(wrong["alias_exact"])
        self.assertFalse(wrong["exact_support_set"])
        self.assertTrue(grade(wire(True, "example", ["a", "b"]))["positive_fully_verified"])

    def test_duplicate_and_unlisted_citations(self):
        for cites in (["a", "a"], ["p4"]):
            out = grade(wire(True, "example", cites))
            self.assertEqual(out["status"], "invalid_response")
            self.assertFalse(out["accepted_citations"])

    def test_false_label_with_answer_is_not_clean(self):
        self.assertTrue(grade(wire(False, None, []), False)["negative_clean_withheld"])
        guesses = grade(wire(False, "example", []), False)
        self.assertTrue(guesses["negative_visible_payload"])
        self.assertFalse(guesses["negative_clean_withheld"])

    def test_precaptured_strata_and_controls(self):
        plans = json.loads((e.HERE / "plan.json").read_bytes())
        orig = [p for p in plans if p["variant"] == "original"]
        self.assertEqual(len(orig), 6)
        self.assertEqual(sorted(p["annotated_packed"] for p in orig if p["positive"]), [0, 1, 2])
        self.assertEqual(len({p["pair"] for p in orig}), 3)
        complete = next(p for p in orig if p["positive"] and p["annotated_packed"] == 2)
        for side, n in (("drop_support", 1), ("drop_distractor", 2)):
            variant = next(p for p in plans if p["variant"] == side)
            self.assertEqual(variant["ordinal"], complete["ordinal"])
            self.assertIn(variant["removed"], complete["packed"])
            self.assertEqual(variant["packed"], [cid for cid in complete["packed"] if cid != variant["removed"]])
            self.assertEqual(variant["annotated_packed"], n)
            self.assertNotEqual(variant["request_sha256"], complete["request_sha256"])

    def test_captured_receipt(self):
        self.assertEqual(e.freeze(), json.loads((e.HERE / "lock.json").read_bytes()))
        plans = json.loads((e.HERE / "plan.json").read_bytes())
        rec = json.loads((e.HERE / "recorded.json").read_bytes())
        self.assertEqual(len(rec["rows"]), 8)
        self.assertEqual(rec["summary"], e.summarize(rec["rows"]))
        for plan, row in zip(plans, rec["rows"], strict=True):
            self.assertEqual(plan, {k: row[k] for k in plan})
            self.assertLessEqual(set(row["accepted_citations"]), set(plan["packed"]))
            if row["exact_support_set"]:
                self.assertEqual(set(row["accepted_citations"]), set(plan["gold"]))
            self.assertRegex(row["response_sha256"], r"^[0-9a-f]{64}$")


if __name__ == "__main__":
    unittest.main()
