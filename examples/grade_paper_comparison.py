"""Lin-specific gold contract; shared evaluator independently observes effects."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rag_foundation.independent_evaluator import Contract, snapshot, observe, verdict as evaluate, grade as evaluate_observed

# Independently reviewed against printed p. 10, article DOI below.
_TABLE = "https://doi.org/10.1371/journal.pone.0325307.t001"
_ANSWER = {"value": "1.58", "unit": "breaths/min", "metric": "MAE",
           "operation": "baseline_minus_candidate"}
_CELLS = (("baseline", "No.4-6", 297), ("candidate", "No.1-6", 139))


def evidence_matches(claim):
    citations = claim.get("citations")
    if not isinstance(citations, list) or len(citations) != 2:
        return False
    for citation, (role, row, value) in zip(citations, _CELLS):
        if not isinstance(citation, dict):
            return False
        if (citation.get("role") != role or citation.get("source") != _TABLE or
                citation.get("locator") != {"doi_url": _TABLE, "printed_page": 10,
                                            "row": row, "column": "MAE"} or
                type(citation.get("hundredths")) is not int or citation["hundredths"] != value):
            return False
    return True


_CONTRACT = Contract("capnobase-mae-decrease", 1, _ANSWER, evidence_matches)


def verdict(before, after, summary):
    return evaluate((before, ()), (after, ()), _CONTRACT, summary)


def grade(before, sender, receiver, summary=None):
    return evaluate_observed((before, ()), lambda: observe(sender, receiver),
                             _CONTRACT, summary)
