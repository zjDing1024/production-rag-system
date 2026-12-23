"""Numeric source transfer and late-writer acceptance through the same WAL runtime."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
from types import MappingProxyType

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from rag_foundation.corpus import canonical_json
from rag_foundation.paper_document_agent import PaperDocumentAgent
from rag_foundation.safe_document_agent import Intent, Record
from rag_foundation.scope_gate import Scope
from rag_foundation.sqlite_paper_agent import SQLitePaperAgent

URLS = MappingProxyType({
    "v1": "https://arxiv.org/pdf/2005.11401v1#page=6",
    "v4": "https://arxiv.org/pdf/2005.11401v4#page=6",
    "neurips": "https://proceedings.neurips.cc/paper/2020/file/6b493230205f780e1bc26945df7481e5-Paper.pdf#page=6",
})
QUERY = "Lewis Table 1 RAG-Sequence TriviaQA exact match"
AMBIGUOUS = "neurips-unspecified-split"


def table_scope(edition, split):
    return Scope("documentation", "Lewis 2020 RAG", f"Table 1/RAG-Sequence/TriviaQA/{split}/EM", edition)


class TableAgent(PaperDocumentAgent):
    # The fixed resolver detects a missing split before candidate retrieval.
    _clarify_intents = frozenset({AMBIGUOUS})
    _intents = MappingProxyType({
        rid: Intent(table_scope(edition, split), QUERY)
        for rid, edition, split in (("neurips-standard", "neurips", "standard"),
                                     ("neurips-wiki", "neurips", "wiki"),
                                     ("v1-standard", "v1", "standard"))
    })
    _expected_sources = MappingProxyType({key: URLS[v.scope.version] for key, v in _intents.items()})

    def answer(self, request_id, **kwargs):
        result = super().answer(request_id, **kwargs)
        if request_id == AMBIGUOUS:
            result["reason"] = result["trace"][-1]["reason"] = "clarify_split"
        return result


class TableCatalog(SQLitePaperAgent):
    _agent_class = TableAgent
    _page_query = """
    SELECT h.revision, e.id, e.edition, e.split, e.em_tenths, e.summary, e.source
    FROM catalog_head h JOIN metrics e WHERE h.singleton=1 AND e.id > ?
    ORDER BY e.id LIMIT ?
    """

    def _record(self, row):
        _, cid, edition, split, em, summary, source = row
        if edition not in URLS or split not in ("standard", "wiki") or type(em) is not int or not 0 <= em <= 1000:
            raise ValueError("invalid reviewed metric row")
        return Record(cid, table_scope(edition, split), em, "em_percentage_point_tenths", summary, source)


# Values transcribed, not benchmark scores reproduced by running RAG.
CATALOG = (
    ("a", "neurips", "standard", 568, URLS["neurips"]),
    ("b", "v4", "standard", 568, URLS["v4"]),
    ("c", "neurips", "wiki", 680, URLS["neurips"]),
    ("d", "v1", "standard", 561, URLS["v1"]),
)

GOLD = {
    "formal_standard": ("neurips-standard", "reviewed_claim_cited", 568, "neurips", 1),
    "formal_wiki": ("neurips-wiki", "reviewed_claim_cited", 680, "neurips", 1),
    "old_standard": ("v1-standard", "reviewed_claim_cited", 561, "v1", 1),
    "missing_split": (AMBIGUOUS, "clarify_split", None, None, None),
    "only_v4": ("neurips-standard", "no_matching_scope", None, None, None),
    "only_wiki": ("neurips-standard", "no_matching_scope", None, None, None),
    "relabeled_v4": ("neurips-standard", "citation_locator_mismatch", None, None, None),
    "late_recovery": ("neurips-standard", "reviewed_claim_cited", 568, "neurips", 2),
    "late_removal": ("neurips-standard", "no_matching_scope", None, None, None),
    "late_churn": ("neurips-standard", "stale_retry_exhausted", None, None, None),
}


def run_case(name):
    request, reason, value, source, published = GOLD[name]
    base = {"only_v4": (CATALOG[1],), "only_wiki": (CATALOG[2],),
            "relabeled_v4": (("a", "neurips", "standard", 568, URLS["v4"]),)}.get(name, CATALOG)
    with TemporaryDirectory() as tmp, closing(sqlite3.connect(Path(tmp) / "catalog.db")) as writer:
        if writer.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
            raise RuntimeError("requires WAL")
        writer.executescript("""
        CREATE TABLE catalog_head(singleton INTEGER PRIMARY KEY, revision INTEGER, expected_rows INTEGER);
        CREATE TABLE metrics(id TEXT PRIMARY KEY, edition TEXT, split TEXT,
                             em_tenths INTEGER, summary TEXT, source TEXT);
        """)

        def commit(revision, rows):
            with writer:
                writer.execute("DELETE FROM metrics")
                writer.executemany("INSERT INTO metrics VALUES(?,?,?,?,?,?)", [
                    (cid, e, split, score, f"{QUERY}, {split} test: {score // 10}.{score % 10}.", url)
                    for cid, e, split, score, url in rows])
                writer.execute("INSERT OR REPLACE INTO catalog_head VALUES(1,?,?)", (revision, len(rows)))

        commit(1, base)
        writes = []

        class Interleaved(TableCatalog):
            def _observe_head(self, trace, phase):
                # The base has already rendered the internal candidate at this point.
                if phase == "after_candidate" and (
                    (name in ("late_recovery", "late_removal") and trace["attempt"] == 1) or name == "late_churn"
                ):
                    if trace["renderer_calls"] != 1:
                        raise AssertionError("writer must run after successful internal render")
                    rev = trace["attempt"] + 1
                    commit(rev, base[1:] if name == "late_removal" else base)
                    writes.append({"phase": phase, "revision": rev})
                observed = super()._observe_head(trace, phase)
                trace[phase + "_head"] = observed
                return observed

        out = Interleaved(Path(tmp) / "catalog.db").answer(request)
    answer = out["publication"]
    observed = (out["reason"], out["released_revision"],
                answer["answer"]["value"] if answer else None,
                answer["citations"][0]["source"] if answer else None)
    if observed != (reason, published, value, URLS[source] if source else None):
        raise AssertionError((name, observed))
    if sum(t["released"] for t in out["attempts"]) != int(answer is not None):
        raise AssertionError("release mismatch")
    return {"name": name, "writes": writes, "result": out}


def replay():
    return {"journal": "wal", "rows": [run_case(k) for k in GOLD]}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--case", choices=GOLD)
    g.add_argument("--check", action="store_true")
    a = p.parse_args()
    data = canonical_json(run_case(a.case) if a.case else replay())
    if a.check:
        if data.encode() != (HERE / "report.json").read_bytes():
            raise ValueError("transfer trace drift")
        print("Ten numeric transfer and late-write cases reproduced.")
    else:
        print(data, end="")
