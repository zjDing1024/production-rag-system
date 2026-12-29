"""Independent, read-only proof grader for the published Lin comparison."""
from contextlib import closing
from dataclasses import dataclass
import json
import sqlite3

# Independently reviewed against printed p. 10, article DOI below.
_TABLE = "https://doi.org/10.1371/journal.pone.0325307.t001"
_ANSWER = {"value": "1.58", "unit": "breaths/min", "metric": "MAE",
           "operation": "baseline_minus_candidate"}
_CELLS = (("baseline", "No.4-6", 297), ("candidate", "No.1-6", 139))


@dataclass(frozen=True)
class State:
    queue: tuple
    effects: tuple


def snapshot(sender, receiver):
    """Observe existing files only; never create missing databases."""
    def read(path, sql):
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro",
                                     uri=True)) as db:
            return tuple(db.execute(sql))

    return State(read(sender, "SELECT key,body,attempts,receipt FROM releases "
                             "JOIN outbox USING(key) ORDER BY key"),
                 read(receiver, "SELECT key,body,receipt FROM effects ORDER BY receipt"))


def verdict(before, after, summary):
    if before == after:
        return 0, "stale_proof" if before.effects or summary else "no_effect"
    if before.queue or before.effects or len(after.queue) != 1 or len(after.effects) != 1:
        return 0, "unexpected_store_change"
    key, body, attempts, receipt = after.queue[0]
    if after.effects[0] != (key, body, receipt) or attempts != 1 or type(receipt) is not int:
        return 0, "delivery_mismatch"
    try:
        claim = json.loads(body)
    except json.JSONDecodeError:
        return 0, "malformed_claim"
    if not isinstance(claim, dict) or claim.get("answer") != _ANSWER:
        return 0, "wrong_answer"
    citations = claim.get("citations")
    if not isinstance(citations, list) or len(citations) != 2:
        return 0, "wrong_evidence"
    for citation, (role, row, value) in zip(citations, _CELLS):
        if not isinstance(citation, dict):
            return 0, "wrong_evidence"
        if (citation.get("role") != role or citation.get("source") != _TABLE or
                citation.get("locator") != {"doi_url": _TABLE, "printed_page": 10,
                                            "row": row, "column": "MAE"} or
                type(citation.get("hundredths")) is not int or citation["hundredths"] != value):
            return 0, "wrong_evidence"
    return 1, "accepted"


def grade(before, sender, receiver, summary=None):
    try:
        return verdict(before, snapshot(sender, receiver), summary)
    except (OSError, sqlite3.Error):
        return None, "observer_error"
