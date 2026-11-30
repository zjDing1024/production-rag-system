from dataclasses import replace
import unittest
from unittest.mock import Mock

from rag_foundation.joint_evidence import JointEvidence, Premise
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope


A = Scope("documentation", "Client", "start", "1.0")
B = Scope("documentation", "Engine", "effect", "1.0")
D = Scope("documentation", "Engine", "context", "1.0")
PA = Premise("client", A, "client start", "state", "open")
PB = Premise("engine", B, "engine effect", "state", "unchanged")
PD = Premise("context", D, "other context", "state", "distinct")
BASE = (
    Record("a", A, "open", "state", "client start open", "https://example.test/client#L7-L9"),
    Record("b", B, "unchanged", "state", "engine effect unchanged", "https://example.test/engine#L1-L2"),
    Record("d", D, "distinct", "state", "other context distinct", "https://example.test/context#other"),
)


def workflow(records=BASE):
    return JointEvidence(_build_index(records), (PA, PB), context=PD, supported_mode="known")


class JointEvidenceTests(unittest.TestCase):
    def test_both_exact_typed_premises_admit_and_pin_sources(self):
        result = workflow().evaluate("known")
        self.assertTrue(result["proof_passed"])
        self.assertEqual(result["ranking_calls"], 3)
        witnesses = result["premise_witnesses"]
        self.assertEqual({key: v["locator"] for key, v in witnesses.items()},
                         {"client": BASE[0].source, "engine": BASE[1].source})
        self.assertEqual([p["required"] for p in result["packed"]], [True, True, False])
        self.assertEqual(result["model_calls"], 0)

    def test_missing_each_or_conflict_checks_both_before_search(self):
        for records, reason in (
                (BASE[1:], "no_matching_scope"), (BASE[::2], "no_matching_scope"),
                (BASE + (replace(BASE[1], chunk_id="x", value="different"),), "reviewed_value_conflict")):
            with self.subTest(reason=reason, records=records):
                obj = workflow(records)
                obj.index.bm25.search = Mock(side_effect=AssertionError("must not rank"))
                result = obj.evaluate("known")
                self.assertEqual(result["reason"], reason)
                self.assertEqual(set(result["preflight"]), {"client", "engine"})
                self.assertEqual(result["ranking_calls"], 0)
                self.assertFalse(result["proof_passed"])
                obj.index.bm25.search.assert_not_called()

    def test_wrong_packed_citation_vs_unlisted_are_distinct(self):
        obj = workflow()
        wrong = obj.evaluate("known", {"client": "a", "engine": "d"})
        self.assertEqual(wrong["reason"], "packed_citation_does_not_support_assigned_premise")
        self.assertIn("d", [h["chunk_id"] for h in wrong["packed"]])
        self.assertEqual(wrong["premise_witnesses"], {})
        self.assertFalse(wrong["proof_passed"])
        self.assertEqual(obj.evaluate("known", {"client": "a", "engine": "x"})["reason"],
                         "premise_citation_not_packed")
        self.assertEqual(obj.evaluate("known", {"client": "a"})["reason"], "invalid_premise_assignment")

    def test_mode_stops_prior_to_any_preflight(self):
        obj = workflow()
        obj.index.assess = Mock(side_effect=AssertionError("mode stops earlier"))
        self.assertEqual(obj.evaluate("other")["reason"], "unsupported_request_mode")
        obj.index.assess.assert_not_called()

    def test_consistent_but_wrong_reviewed_value_stops(self):
        wrong = replace(BASE[1], value="wrong")
        obj = workflow((BASE[0], wrong, BASE[2]))
        obj.index.bm25.search = Mock(side_effect=AssertionError("must not rank"))
        result = obj.evaluate("known")
        self.assertEqual(result["reason"], "reviewed_premise_value_mismatch")
        obj.index.bm25.search.assert_not_called()

    def test_fixed_optional_context_is_not_required(self):
        obj = workflow(BASE[:2])
        result = obj.evaluate("known")
        self.assertTrue(result["proof_passed"])
        self.assertEqual(result["ranking_calls"], 2)
        self.assertEqual([chunk["chunk_id"] for chunk in result["packed"]], ["a", "b"])
