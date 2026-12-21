"""Exercise the actual DocumentAgent workflow, including fault-injected catalogs."""
import json
from dataclasses import replace
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from rag_foundation.corpus import canonical_json
from rag_foundation.paper_document_agent import PaperDocumentAgent, RECORDS, TACL_URL

# Fixed before execution. Expected outcome is separate from agent input.
# Values: status, reason, value, source, retrieval/ranking/render call counts.
GOLD = {
    "v1": ("answered", "reviewed_claim_cited", "left",
           "https://arxiv.org/pdf/2108.00573v1#page=1", 1, 1, 1),
    "v3": ("answered", "reviewed_claim_cited", "right",
           "https://arxiv.org/pdf/2108.00573v3#page=1", 1, 1, 1),
    "tacl": ("answered", "reviewed_claim_cited", "right",
             "https://aclanthology.org/2022.tacl-1.31.pdf#page=2", 1, 1, 1),
    "v3-only": ("stopped", "no_matching_scope", None, None, 1, 0, 0),
    "wrong-page": ("stopped", "citation_locator_mismatch", None, None, 1, 1, 0),
    "relabeled-artifact": ("stopped", "citation_locator_mismatch", None, None, 1, 1, 0),
    "unspecified": ("stopped", "clarify_edition", None, None, 0, 0, 0),
    "render-drift": ("stopped", "citation_render_mismatch", None, None, 1, 1, 1),
}
V1, V3, TACL = RECORDS
CASES = {
    "v1": ("musique-v1-panel", RECORDS),
    "v3": ("musique-v3-panel", RECORDS),
    "tacl": ("musique-tacl-panel", RECORDS),
    "v3-only": ("musique-tacl-panel", (V3,)),
    "wrong-page": ("musique-tacl-panel", (replace(TACL, source=TACL_URL.replace("page=2", "page=1")),)),
    "relabeled-artifact": ("musique-tacl-panel", (replace(TACL, source=V3.source),)),
    "unspecified": ("musique-unspecified-panel", RECORDS),
    "render-drift": ("musique-tacl-panel", RECORDS),
}


def run_case(name):
    intent, records = CASES[name]

    class TracedAgent(PaperDocumentAgent):
        _records = records

        def __init__(self):
            super().__init__()
            self.render_calls = 0

        def _render_locator(self, locator):
            self.render_calls += 1
            source = super()._render_locator(locator)
            return source + "#L1-L1" if name == "render-drift" else source

    agent = TracedAgent()
    receipt = agent.answer(intent)
    answer = receipt["answer"]
    citations = receipt["citations"]
    observed = (receipt["status"], receipt["reason"], answer["value"] if answer else None,
                citations[0]["source"] if citations else None, receipt["retrieval_attempts"],
                receipt["ranking_attempts"], agent.render_calls)
    if observed != GOLD[name] or len(citations) != int(answer is not None):
        raise AssertionError((name, observed, GOLD[name]))
    if receipt["model_calls"] != 0 or (answer and answer["unit"] != "panel"):
        raise AssertionError("model or typed answer contract changed")
    return {"case": name, "receipt": receipt, "render_calls": agent.render_calls}


def replay():
    rows = [run_case(name) for name in CASES]
    return {"case_count": len(rows), "answered": sum(r["receipt"]["status"] == "answered" for r in rows),
            "stopped": sum(r["receipt"]["status"] == "stopped" for r in rows),
            "model_calls": sum(r["receipt"]["model_calls"] for r in rows), "rows": rows}


if __name__ == "__main__":
    rendered = canonical_json(replay())
    if sys.argv[1:] == ["--check"]:
        if (HERE / "report.json").read_bytes() != rendered.encode("utf-8"):
            raise AssertionError("receipt drift")
        print("Eight paper Agent cases match frozen receipts.")
    elif sys.argv[1:]:
        raise SystemExit("only --check is supported")
    else:
        print(rendered, end="")
