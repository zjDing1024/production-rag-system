"""Opt-in reviewed Figure 1 questions with edition-bound PDF citations.

The local summaries are original paraphrases, not PDF excerpts. This adapter
does not fetch or parse PDFs, resolve free text, or infer semantic entailment.
"""
import argparse
from types import MappingProxyType

from .corpus import canonical_json
from .safe_document_agent import DocumentAgent, Intent, Record
from .scope_gate import Scope

V1_URL = "https://arxiv.org/pdf/2108.00573v1#page=1"
V3_URL = "https://arxiv.org/pdf/2108.00573v3#page=1"
TACL_URL = "https://aclanthology.org/2022.tacl-1.31.pdf#page=2"


def scope(edition):
    return Scope("documentation", "MuSiQue", "Figure 1.connected_panel", edition)


INTENTS = MappingProxyType({
    "musique-v1-panel": Intent(scope("arxiv-v1"), "MuSiQue Figure 1 connected panel"),
    "musique-v3-panel": Intent(scope("arxiv-v3"), "MuSiQue Figure 1 connected panel"),
    "musique-tacl-panel": Intent(scope("tacl"), "MuSiQue Figure 1 connected panel"),
})

EXPECTED_SOURCES = MappingProxyType({
    "musique-v1-panel": V1_URL,
    "musique-v3-panel": V3_URL,
    "musique-tacl-panel": TACL_URL,
})

RECORDS = (
    Record("musique-v1", scope("arxiv-v1"), "left", "panel",
           "MuSiQue Figure 1: the connected panel in the first arXiv edition is on the left.", V1_URL),
    Record("musique-v3", scope("arxiv-v3"), "right", "panel",
           "MuSiQue Figure 1: the connected panel in arXiv version three is on the right.", V3_URL),
    Record("musique-tacl", scope("tacl"), "right", "panel",
           "MuSiQue Figure 1: the connected panel in the TACL edition is on the right.", TACL_URL),
)


class PaperDocumentAgent(DocumentAgent):
    """Same bounded retrieval and review path; a fixed paper-specific catalog."""
    _intents = INTENTS
    _records = RECORDS
    _expected_sources = EXPECTED_SOURCES
    _clarify_intents = frozenset({"musique-unspecified-panel"})

    def _citation_source(self, owner):
        # Internal candidate locator, not a released citation.
        return owner.source_url

    def _render_locator(self, source):
        return source

    def answer(self, request_id, **kwargs):
        receipt = super().answer(request_id, **kwargs)
        if request_id in self._clarify_intents:
            receipt["reason"] = "clarify_edition"
            receipt["trace"][-1]["reason"] = "clarify_edition"
        if receipt["status"] != "answered":
            return receipt

        # The base receipt is internal. The new gate is the only release path.
        citation, = receipt["citations"]
        receipt["trace"][-1]["event"] = "candidate_cite"

        def stop(reason):
            receipt.update(status="stopped", reason=reason, answer=None, citations=[])
            receipt["trace"].append({"event": "stop", "reason": reason})
            return receipt

        expected = self._expected_sources[request_id]
        owner = next(chunk for chunk in self._index.chunks if chunk.id == citation["chunk_id"])
        if owner.source_url != expected or citation["source"] != expected:
            return stop("citation_locator_mismatch")
        rendered = self._render_locator(citation["source"])
        if rendered != expected:
            return stop("citation_render_mismatch")
        citation["source"] = rendered
        receipt["trace"].append({"event": "release", "chunk_id": citation["chunk_id"]})
        return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", choices=sorted(set(INTENTS) | PaperDocumentAgent._clarify_intents))
    args = parser.parse_args()
    print(canonical_json(PaperDocumentAgent().answer(args.request)), end="")


if __name__ == "__main__":
    main()
