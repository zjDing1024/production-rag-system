"""Review two Lin et al. table rows, then deliver only a released citation."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from rag_foundation import release_outbox as outbox
from rag_foundation.paper_document_agent import PaperDocumentAgent
from rag_foundation.safe_document_agent import Intent, Record
from rag_foundation.scope_gate import Scope
from rag_foundation.sqlite_paper_agent import SQLitePaperAgent

DOI = "10.1371/journal.pone.0325307"
TABLE1 = f"https://doi.org/{DOI}.t001"
TABLE2 = f"https://doi.org/{DOI}.t002"
REQUEST = "lin-bidmc-rqi-pca-mae"
EDITION = "PLOS ONE published 2025-06-17"
UNIT = "hundredths_of_breaths_per_minute"


def scope(cohort, method, signal):
    return Scope("documentation", DOI, f"{cohort}/{method}/{signal}/MAE", EDITION)


QUERY = "Lin BIDMC ECG and PPG RQI-PCA respiratory rate MAE"
REVIEWED = (
    ("bidmc", "BIDMC", "RQI-PCA", "ECG+PPG", 329,
     f"{QUERY}: 3.29 breaths/min (Table 2, PDF page 11).", TABLE2),
    ("capnobase", "CapnoBase", "EFM", "ECG", 329,
     "Lin CapnoBase EFM respiratory rate MAE: 3.29 breaths/min (Table 1, PDF page 10).", TABLE1),
)


class LinMetricsAgent(PaperDocumentAgent):
    _intents = MappingProxyType({REQUEST: Intent(scope("BIDMC", "RQI-PCA", "ECG+PPG"), QUERY)})
    _expected_sources = MappingProxyType({REQUEST: TABLE2})
    _clarify_intents = frozenset()


class LinCatalog(SQLitePaperAgent):
    _agent_class = LinMetricsAgent
    _page_query = """
    SELECT h.revision, e.id, e.cohort, e.method, e.signal, e.mae, e.summary, e.source
    FROM catalog_head h JOIN metrics e WHERE h.singleton=1 AND e.id > ?
    ORDER BY e.id LIMIT ?
    """

    def _record(self, row):
        _, cid, cohort, method, signal, mae, summary, source = row
        if type(mae) is not int or mae < 0:
            raise ValueError("invalid reviewed MAE")
        return Record(cid, scope(cohort, method, signal), mae, UNIT, summary, source)


def catalog_at(path, rows):
    with closing(sqlite3.connect(path)) as db:
        if db.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            raise RuntimeError("SQLite WAL required")
        db.executescript("""
            CREATE TABLE catalog_head (singleton INTEGER PRIMARY KEY, revision INTEGER,
                expected_rows INTEGER);
            CREATE TABLE metrics (id TEXT PRIMARY KEY, cohort TEXT, method TEXT, signal TEXT,
                mae INTEGER, summary TEXT, source TEXT);
        """)
        with db:
            db.execute("INSERT INTO catalog_head VALUES (1,1,?)", (len(rows),))
            db.executemany("INSERT INTO metrics VALUES (?,?,?,?,?,?,?)", rows)
    return LinCatalog(path, page_size=1)


def deliver_decision(sender, receiver, decision):
    if decision["publication"] is None:
        return None
    key = outbox.stage(sender, REQUEST + "/local-reviewer", decision)
    return outbox.dispatch(sender, key, lambda k, b: outbox.receive(receiver, k, b),
                           retry_safe=True)


def scenario(rows):
    with TemporaryDirectory() as directory:
        catalog, sender, receiver = (Path(directory) / name
                                     for name in ("catalog.db", "sender.db", "receiver.db"))
        decision = catalog_at(catalog, rows).answer(REQUEST)
        outbox.initialize(sender, receiver)
        receipt = deliver_decision(sender, receiver, decision)
        if deliver_decision(sender, receiver, decision) != receipt:
            raise RuntimeError("unstable receipt")
        with closing(sqlite3.connect(sender)) as db:
            queued = db.execute(
                "SELECT key,body,attempts,receipt FROM releases JOIN outbox USING(key)"
            ).fetchall()
        with closing(sqlite3.connect(receiver)) as db:
            received = db.execute("SELECT key,body,receipt FROM effects").fetchall()
        if queued:
            if len(queued) != 1 or len(received) != 1:
                raise RuntimeError("unexpected delivery multiplicity")
            key, body, attempts, ack = queued[0]
            if ((key, body, ack) != received[0] or ack != receipt or attempts != 1 or
                    json.loads(body) != decision["publication"]):
                raise RuntimeError("persisted payload or receipt differs")
        elif received or receipt is not None or decision["publication"] is not None:
            raise RuntimeError("publication or effect without queued evidence")
    publication = decision["publication"]
    return {"reason": decision["reason"], "catalog_revision": decision["released_revision"],
            "answer": publication["answer"] if publication else None,
            "citation": publication["citations"][0]["source"] if publication else None,
            "queued": len(queued), "recipient_effects": len(received), "receipt": receipt,
            "model_calls": decision["model_calls"]}


def replay():
    correct, distractor = REVIEWED
    cases = {
        "reviewed_table_2": scenario(REVIEWED),
        "same_number_wrong_locator": scenario((correct[:-1] + (TABLE1,), distractor)),
        "same_number_wrong_scope": scenario((distractor,)),
    }
    expected = (
        ("reviewed_claim_cited", 1, 329, TABLE2, 1, 1, 1, 0),
        ("citation_locator_mismatch", None, None, None, 0, 0, None, 0),
        ("no_matching_scope", None, None, None, 0, 0, None, 0),
    )
    actual = tuple((r["reason"], r["catalog_revision"], r["answer"]["value"] if r["answer"] else None,
                    r["citation"], r["queued"], r["recipient_effects"], r["receipt"], r["model_calls"])
                   for r in cases.values())
    if actual != expected:
        raise RuntimeError(actual)
    return cases


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
