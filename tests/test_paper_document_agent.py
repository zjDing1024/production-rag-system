import json
import runpy
import unittest
from pathlib import Path

from rag_foundation.corpus import digest
from rag_foundation.paper_document_agent import PaperDocumentAgent, INTENTS, EXPECTED_SOURCES

HERE = Path(__file__).resolve().parents[1] / "experiments" / "paper-agent-integration-v1"
REPLAY = runpy.run_path(str(HERE / "replay.py"))


class PaperDocumentAgentTest(unittest.TestCase):
    def test_frozen_receipts(self):
        self.assertEqual(REPLAY["replay"](), json.loads((HERE / "report.json").read_text()))

    def test_actual_pdf_locator_and_local_span(self):
        for request in INTENTS:
            with self.subTest(request=request):
                receipt = PaperDocumentAgent().answer(request)
                citation, = receipt["citations"]
                self.assertEqual(citation["source"], EXPECTED_SOURCES[request])
                self.assertEqual(citation["summary_sha256"], digest(citation["quote"].encode("utf-8")))
                self.assertEqual(citation["end_char"], len(citation["quote"]))
                self.assertFalse(receipt["semantic_entailment_checked"])

    def test_wrong_artifact_stops_before_render(self):
        row = REPLAY["run_case"]("relabeled-artifact")
        self.assertEqual(row["render_calls"], 0)
        self.assertEqual(row["receipt"]["citations"], [])

    def test_wrong_page_stops_before_render(self):
        row = REPLAY["run_case"]("wrong-page")
        self.assertEqual(row["render_calls"], 0)
        self.assertIsNone(row["receipt"]["answer"])

    def test_missing_scope_stops_before_ranking(self):
        row = REPLAY["run_case"]("v3-only")
        self.assertEqual(row["receipt"]["ranking_attempts"], 0)

    def test_ambiguity_stops_before_retrieval(self):
        receipt = PaperDocumentAgent().answer("musique-unspecified-panel")
        self.assertEqual(receipt["reason"], "clarify_edition")
        self.assertEqual(receipt["retrieval_attempts"], 0)

    def test_rendered_locator_checked_separately(self):
        row = REPLAY["run_case"]("render-drift")
        self.assertEqual(row["render_calls"], 1)
        self.assertEqual(row["receipt"]["citations"], [])

    def test_explicit_scope_mismatch(self):
        result = PaperDocumentAgent().answer("musique-v1-panel",
            expected_scope=INTENTS["musique-tacl-panel"].scope)
        self.assertEqual(result["reason"], "intent_scope_mismatch")
        self.assertEqual(result["retrieval_attempts"], 0)
