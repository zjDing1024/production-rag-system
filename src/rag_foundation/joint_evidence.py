"""Deterministic two-premise verification over an operator-owned reviewed catalog.

This service does not discover the rule, infer scopes, execute a database
operation, or validate arbitrary prose entailment.
"""
from dataclasses import dataclass

from .provenance_pipeline import ProvenancePipeline
from .scope_gate import Scope
from .scoped_pipeline import ClaimIndex

CONTEXT_CHARACTERS = 512
SCAN_LIMIT = 16


@dataclass(frozen=True)
class Premise:
    label: str
    scope: Scope
    query: str
    unit: str
    value: str | int

    def __post_init__(self):
        if (type(self.label) is not str or not self.label.isidentifier()
                or len(self.label) > 64 or not self.label.isascii()
                or not isinstance(self.scope, Scope)
                or type(self.query) is not str or not 0 < len(self.query.strip()) <= 512
                or type(self.unit) is not str or not self.unit or type(self.value) not in (str, int)):
            raise ValueError("expected a bounded typed premise plan")

    def matches(self, claim):
        return (claim is not None and type(claim.value) is type(self.value)
                and self.unit == claim.unit and self.value == claim.value)


class JointEvidence:
    """One distinct top-1 source per required premise, plus optional context."""

    def __init__(self, index, premises, *, supported_mode, context=None):
        if not isinstance(index, ClaimIndex):
            raise ValueError("an index-owned ClaimIndex is required")
        if (type(premises) is not tuple or len(premises) != 2
                or any(not isinstance(p, Premise) for p in premises)
                or type(supported_mode) is not str or not supported_mode
                or (context is not None and not isinstance(context, Premise))):
            raise ValueError("two explicit premises and a supported mode are required")
        active = premises + ((context,) if context else ())
        if len({p.label for p in active}) != len(active) or len({p.scope for p in active}) != len(active):
            raise ValueError("required and optional roles must have distinct labels and scopes")
        self.index, self.premises, self.context = index, premises, context
        self.supported_mode = supported_mode

    def evaluate(self, mode, candidate_assignment=None):
        result = {
            "status": "stopped", "reason": None, "mode": mode, "preflight": {},
            "rankings": {}, "packed": [], "premise_witnesses": {}, "ranking_calls": 0,
            "model_calls": 0, "proof_passed": False,
            "verification": "operator_reviewed_exact_typed_premises",
        }
        if type(mode) is not str or mode != self.supported_mode:
            return {**result, "reason": "unsupported_request_mode"}
        # Check both conjuncts before spending any lexical retrieval or admitting
        # an optional candidate. Keep both preflight traces even if one fails.
        for premise in self.premises:
            report = self.index.assess(premise.scope, SCAN_LIMIT)
            if report["status"] == "consistent" and not all(
                premise.matches(self.index.claims[cid]) for cid in report["matched_ids"]
            ):
                report = {**report, "status": "unknown", "reason": "reviewed_premise_value_mismatch"}
            result["preflight"][premise.label] = report
        for report in result["preflight"].values():
            if report["status"] != "consistent":
                return {**result, "reason": report["reason"]}

        pipeline = ProvenancePipeline(self.index)
        matching = {}
        for role in self.premises + ((self.context,) if self.context else ()):
            required = role in self.premises
            if not required:
                probe = self.index.assess(role.scope, SCAN_LIMIT)
                if probe["status"] != "consistent" or not all(
                    role.matches(self.index.claims[cid]) for cid in probe["matched_ids"]
                ):
                    continue
            outcome = pipeline.answer(role.query, role.scope, k=1, scope_gate=True,
                                      context_characters=CONTEXT_CHARACTERS, scan_limit=SCAN_LIMIT)
            result["rankings"][role.label] = outcome["ranking"]
            result["ranking_calls"] += int(outcome["ranking"] is not None)
            if not outcome["context"]:
                if required:
                    return {**result, "reason": outcome["reason"]}
                continue
            hit, = outcome["context"]
            cid = hit["chunk_id"]
            if self.index.scopes[cid] != role.scope or not role.matches(self.index.claims[cid]):
                raise ValueError("packed result does not match the operator-reviewed role")
            result["packed"].append({"role": role.label, "required": required, **hit})
            if required:
                matching[role.label] = cid

        assignment = matching if candidate_assignment is None else candidate_assignment
        if (type(assignment) is not dict or set(assignment) != set(matching)
                or any(type(cid) is not str for cid in assignment.values())):
            return {**result, "reason": "invalid_premise_assignment"}
        by_id = {hit["chunk_id"]: hit for hit in result["packed"]}
        if any(cid not in by_id for cid in assignment.values()):
            return {**result, "reason": "premise_citation_not_packed"}
        for premise in self.premises:
            cid = assignment[premise.label]
            if self.index.scopes[cid] != premise.scope or not premise.matches(self.index.claims[cid]):
                return {**result, "reason": "packed_citation_does_not_support_assigned_premise"}
        # Only reveal a verified conjunction once all required assignments pass.
        result["premise_witnesses"] = {
            label: {"chunk_id": cid, **by_id[cid]["provenance"]} for label, cid in assignment.items()
        }
        return {**result, "status": "admitted", "reason": "all_reviewed_premises_supported",
                "proof_passed": True}
