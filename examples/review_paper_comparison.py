"""Release a typed difference only after verifying both reviewed table cells."""
from contextlib import closing, nullcontext
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_paper_delivery import DOI, EDITION, TABLE1, UNIT, outbox
from rag_foundation.paper_document_agent import PaperDocumentAgent
from rag_foundation.safe_document_agent import Intent, Record
from rag_foundation.scope_gate import Scope
from rag_foundation.sqlite_paper_agent import SQLitePaperAgent

BASELINE = "capnobase-ppg-only"
CANDIDATE = "capnobase-ecg-ppg"
REQUEST = "capnobase-mae-decrease"
DISPLAY_UNIT = "breaths/min"


def cell_scope(row, metric):
    return Scope("documentation", DOI, f"Table 1/CapnoBase/RQI-PCA/{row}/{metric}", EDITION)


def cell_locator(row, metric):
    # The DOI is navigable; the printed page, row and column are separate fields.
    return {"doi_url": TABLE1, "printed_page": 10, "row": row, "column": metric}


REVIEWED = (
    ("a", "No.4-6", "MAE", 297),
    ("b", "No.1-6", "MAE", 139),
    ("c", "No.1-3", "MAE", 160),
    ("d", "No.4-6", "RMSE", 618),
    ("e", "No.1-6", "RMSE", 370),
)


class ComparisonAgent(PaperDocumentAgent):
    _intents = MappingProxyType({
        BASELINE: Intent(cell_scope("No.4-6", "MAE"), "PPG only respiratory rate"),
        CANDIDATE: Intent(cell_scope("No.1-6", "MAE"), "ECG and PPG respiratory rate"),
    })
    _expected_sources = MappingProxyType({BASELINE: TABLE1, CANDIDATE: TABLE1})
    _clarify_intents = frozenset()
    operand_rows = ("No.4-6", "No.1-6")
    metric = "MAE"
    display_unit = DISPLAY_UNIT

    def answer(self, request_id):
        aggregate = dict(status="stopped", reason=None, answer=None, citations=[],
                         ranking_attempts=0, retrieval_attempts=0)
        if request_id != REQUEST:
            return dict(aggregate, reason="unknown_comparison")
        if self.operand_rows != ("No.4-6", "No.1-6"):
            return dict(aggregate, reason="operand_role_mismatch")
        if self.metric != "MAE":
            return dict(aggregate, reason="metric_mismatch")
        if self.display_unit != DISPLAY_UNIT:
            return dict(aggregate, reason="output_unit_mismatch")

        citations, values = [], []
        for role, operand, row in zip(("baseline", "candidate"),
                                      (BASELINE, CANDIDATE), self.operand_rows):
            # A duplicated scoped cell cannot be disambiguated by ranking.
            if sum(record.scope == cell_scope(row, self.metric)
                   for record in self._records) > 1:
                return dict(aggregate, reason=f"{role}:ambiguous_cell")
            checked = super().answer(operand)
            for counter in ("ranking_attempts", "retrieval_attempts"):
                aggregate[counter] += checked[counter]
            if checked["status"] != "answered":
                return dict(aggregate, reason=f"{role}:" + checked["reason"])
            value = checked["answer"]["value"]
            if type(value) is not int or value < 0 or checked["answer"]["unit"] != UNIT:
                return dict(aggregate, reason=f"{role}:invalid_typed_value")
            citations.append(dict(checked["citations"][0], role=role,
                                  locator=cell_locator(row, self.metric), hundredths=value))
            values.append(value)
        difference = values[0] - values[1]
        sign = "-" if difference < 0 else ""
        whole, fractional = divmod(abs(difference), 100)
        return dict(aggregate, status="answered", reason="reviewed_comparison",
                    answer={"value": f"{sign}{whole}.{fractional:02d}", "unit": DISPLAY_UNIT,
                            "metric": self.metric, "operation": "baseline_minus_candidate"},
                    citations=citations)


class ComparisonCatalog(SQLitePaperAgent):
    _agent_class = ComparisonAgent
    _page_query = """
    SELECT h.revision, e.id, e.row_label, e.metric, e.value
    FROM catalog_head h JOIN cells e WHERE h.singleton=1 AND e.id > ?
    ORDER BY e.id LIMIT ?
    """

    def _record(self, row):
        _, cell_id, label, metric, value = row
        return Record(cell_id, cell_scope(label, metric), value, UNIT,
                      f"CapnoBase RQI-PCA {label} respiratory rate {metric}", TABLE1)


def scenario(rows=REVIEWED, *, operand_rows=None, metric="MAE", unit=DISPLAY_UNIT, workspace=None):
    """Use a new catalog in the supplied harness workspace, or a private temp directory."""
    with (TemporaryDirectory() if workspace is None else nullcontext(workspace)) as directory:
        catalog, sender, receiver = (Path(directory) / name
                                     for name in ("catalog.db", "sender.db", "receiver.db"))
        with closing(sqlite3.connect(catalog)) as db:
            if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                raise RuntimeError("SQLite WAL required")
            db.executescript("""
                CREATE TABLE catalog_head (singleton INTEGER PRIMARY KEY, revision INTEGER,
                    expected_rows INTEGER);
                CREATE TABLE cells (id TEXT PRIMARY KEY, row_label TEXT NOT NULL,
                    metric TEXT NOT NULL, value INTEGER NOT NULL);
            """)
            with db:
                db.execute("INSERT INTO catalog_head VALUES (1,1,?)", (len(rows),))
                db.executemany("INSERT INTO cells VALUES (?,?,?,?)", rows)

        class RequestedComparison(ComparisonAgent):
            display_unit = unit

        if operand_rows is not None:
            RequestedComparison.operand_rows = operand_rows
        RequestedComparison.metric = metric
        reader = ComparisonCatalog(catalog, page_size=1)
        reader._agent_class = RequestedComparison
        decision = reader.answer(REQUEST)
        publication = decision["publication"]
        outbox.initialize(sender, receiver)
        receipt = None
        if publication is not None:
            key = outbox.stage(sender, REQUEST, decision)
            deliver = lambda k, b: outbox.receive(receiver, k, b)
            receipt = outbox.dispatch(sender, key, deliver, retry_safe=True)
            if outbox.dispatch(sender, key, deliver, retry_safe=True) != receipt:
                raise RuntimeError("receipt changed on retry")
        with closing(sqlite3.connect(sender)) as db:
            queued = db.execute(
                "SELECT key,body,attempts,receipt FROM releases JOIN outbox USING(key)"
            ).fetchall()
        with closing(sqlite3.connect(receiver)) as db:
            effects = db.execute("SELECT key,body,receipt FROM effects").fetchall()
        if publication is not None:
            if len(queued) != 1 or len(effects) != 1:
                raise RuntimeError("unexpected delivery multiplicity")
            key, body, attempts, ack = queued[0]
            if ((key, body, ack) != effects[0] or ack != receipt or attempts != 1 or
                    json.loads(body) != publication):
                raise RuntimeError("receiver did not persist the released proof")
        elif queued or effects or receipt is not None:
            raise RuntimeError("stopped comparison reached delivery")
        return {"reason": decision["reason"], "revision": decision["released_revision"],
                "publication": publication, "queued": len(queued), "effects": len(effects),
                "receipt": receipt, "model_calls": decision["model_calls"],
                "observed_revisions": [a["revision"] for a in decision["attempts"]]}


def replay():
    return {
        "correct": scenario(),
        "wrong_baseline": scenario(operand_rows=("No.1-3", "No.1-6")),
        "wrong_metric": scenario(metric="RMSE"),
        "wrong_unit": scenario(unit="%"),
        "missing_candidate": scenario(tuple(row for row in REVIEWED if row[0] != "b")),
    }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
