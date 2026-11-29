"""One-source output, provenance, and pre-dispatch controls."""
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from rag_foundation.corpus import write_chunks
from rag_foundation.one_source_answer import (LoopbackDurationClient, answer, build_request,
                                             scoped_plan, validate_receipt)
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope

ROOT = Path(__file__).resolve().parents[1]
SCOPE = Scope("documentation", "fixture", "timer.default", "1.0.0")
URL = "https://example.test/pinned.md#L11-L14"
RECORD = Record("timer", SCOPE, 10, "s", "Fixture timer default is 10 s.", URL)


def wire(value=10, unit="s", ids=None, abstain=False, http=200):
    ids = ["timer"] if ids is None else ids
    raw = {"citations": ids, "abstain": abstain, "value": value, "unit": unit}
    return {"http_status": http, "reason": "fixture", "body": json.dumps({"choices": [
        {"finish_reason": "stop", "message": {"content": json.dumps(raw)}}]})}


class OneSourceTests(unittest.TestCase):
    def setUp(self):
        self.index = _build_index([RECORD])
        self.query = "Fixture timer default"
        self.context = scoped_plan(self.index, self.query, SCOPE)["context"]

    def test_only_answer_max_items_changes_between_arm_payloads(self):
        strict = build_request(self.query, self.context)
        previous = build_request(self.query, self.context, legacy=True)
        def citations(req, branch):
            return req["response_format"]["json_schema"]["schema"]["anyOf"][branch]["properties"]["citations"]
        self.assertEqual(citations(strict, 0)["minItems"], 1)
        self.assertEqual(citations(strict, 0)["maxItems"], 1)
        self.assertEqual(citations(previous, 0)["maxItems"], 3)
        self.assertEqual(citations(strict, 1)["maxItems"], 0)
        citations(strict, 0)["maxItems"] = 3
        self.assertEqual(strict, previous)

    def test_accepted_id_uses_exact_upstream_locator(self):
        result = validate_receipt(wire(), self.context)
        self.assertEqual(result["status"], "answered")
        self.assertEqual(result["answer"], {"value": 10, "unit": "s"})
        self.assertEqual(result["citations"][0]["locator"], URL)
        self.assertEqual(result["citations"][0]["chunk_id"], "timer")

    def test_empty_duplicate_and_unlisted_are_distinct_from_raw_duration(self):
        for ids, reason in (([], "citation_cardinality"), (["timer", "timer"], "citation_cardinality"),
                            (["neighbor"], "unlisted_citation")):
            result = validate_receipt(wire(ids=ids), self.context)
            self.assertEqual((result["status"], result["reason"]), ("invalid_response", reason))
            self.assertEqual(result["raw_fields"], {"value": 10, "unit": "s"})
            self.assertIsNone(result["answer"])
            self.assertEqual(result["citations"], [])

    def test_bare_abstention_differs_from_empty_answer_and_transport(self):
        stop = validate_receipt(wire(None, None, [], True), self.context)
        self.assertEqual(stop["status"], "model_abstention")
        invalid = validate_receipt(wire(None, None, [], False), self.context)
        self.assertEqual(invalid["status"], "invalid_response")
        self.assertEqual(validate_receipt(wire(None, None, ["timer"], True), self.context)["reason"],
                         "invalid_abstention")
        self.assertEqual(validate_receipt(wire(http=503), self.context)["status"], "transport_error")

    def test_preserve_zero_but_reject_untyped_or_noncanonical_values(self):
        zero = validate_receipt(wire(0, "ms"), self.context)
        self.assertEqual(zero["answer"], {"value": 0, "unit": "ms"})
        for value, unit in ((False, "s"), (10.0, "s"), ("10", "s"), (10, "seconds")):
            self.assertEqual(validate_receipt(wire(value, unit), self.context)["reason"],
                             "invalid_duration_fields")

    def test_missing_evidence_stops_before_client_dispatch(self):
        client = Mock(side_effect=AssertionError("scope gate must run before model"))
        wrong = Scope("documentation", "fixture", "other.default", "1.0.0")
        output = answer(self.index, self.query, wrong, client)
        self.assertEqual(output["model_calls"], 0)
        self.assertEqual(output["plan"]["reason"], "no_matching_scope")
        self.assertIsNone(output["plan"]["ranking"])
        client.assert_not_called()

    def test_public_workflow_dispatches_strict_and_does_not_claim_entailment(self):
        client = Mock(return_value=wire())
        output = answer(self.index, self.query, SCOPE, client)
        self.assertEqual(output["model_calls"], 1)
        self.assertEqual(output["semantic_support"], "unverified")
        self.assertEqual(output["generation"]["status"], "answered")
        self.assertEqual(client.call_args.args[0], build_request(self.query, self.context))

    def test_endpoint_rejects_outside_loopback_and_credentials(self):
        for url in ("http://example.test:8080", "https://127.0.0.1:8080",
                    "http://a:b@127.0.0.1:8080", "http://127.0.0.1:8080/other"):
            with self.assertRaises(ValueError):
                LoopbackDurationClient(url)

    def test_actual_module_cli_offline(self):
        with tempfile.TemporaryDirectory() as home:
            chunks, catalog, request = [Path(home) / name for name in ("chunks", "catalog", "request")]
            write_chunks(list(self.index.chunks), chunks)
            entry = asdict(self.index.claims["timer"])
            entry.update(reviewed=True, chunk_text_sha256=self.index.chunks[0].source_sha256)
            catalog.write_text(json.dumps({"schema_version": 1, "complete": True,
                                          "chunks_sha256": self.index.fingerprint, "entries": [
                                                  {"chunk_id": "timer", "scope": asdict(SCOPE), "claim": entry}]}))
            request.write_text(json.dumps({"query": self.query, "scope": asdict(SCOPE)}))
            result = subprocess.run([sys.executable, "-B", "-m", "rag_foundation.one_source_answer",
                                     "--chunks", str(chunks), "--catalog", str(catalog),
                                     "--request", str(request)], cwd=ROOT, check=True, capture_output=True,
                                    env={"PYTHONPATH": str(ROOT / "src")})
        answer = json.loads(result.stdout)
        self.assertEqual(answer["model_calls"], 0)
        self.assertEqual(answer["plan"]["context"][0]["citation"], URL)
        self.assertIsNone(answer["generation"])
