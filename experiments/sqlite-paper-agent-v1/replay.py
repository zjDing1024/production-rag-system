"""Run the real SQLite-to-Agent path with a writer committed between page reads."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))

from rag_foundation.corpus import canonical_json
from rag_foundation.paper_document_agent import TACL_URL, V3_URL
from rag_foundation.sqlite_paper_agent import SQLitePaperAgent

REQUEST = "musique-tacl-panel"


def commit(writer, revision, panels, *, wrong_page=False, expected=3):
    # These are authored controls, not competing claims from the PDF.
    with writer:
        writer.execute("DELETE FROM evidence")
        writer.executemany("INSERT INTO evidence VALUES(?,?,?,?,?)", [
            (cid, edition, panel, f"Reviewed control for MuSiQue Figure 1 connected panel: {panel}.", source)
            for cid, edition, panel, source in zip(
                ("a", "b", "c"), ("tacl", "arxiv-v3", "tacl"),
                (panels[0], "right", panels[1]),
                (TACL_URL.replace("page=2", "page=1") if wrong_page else TACL_URL,
                 V3_URL, TACL_URL))])
        writer.execute("INSERT OR REPLACE INTO catalog_head VALUES(1,?,?)", (revision, expected))


def run_case(name):
    cases = {
        "stable_a": ("latest", 1, (), 8, ("right", "right"), False),
        "stable_b": ("latest", 2, (), 8, ("right", "right"), False),
        "as_of": ("as_of", 1, (2,), 8, ("right", "right"), False),
        "latest_restart": ("latest", 1, (2,), 8, ("right", "right"), False),
        "latest_churn": ("latest", 1, (2, 3), 8, ("right", "right"), False),
        "truncated": ("latest", 1, (), 1, ("right", "left"), False),
        "conflict": ("latest", 1, (), 8, ("right", "left"), False),
        "wrong_page": ("latest", 1, (), 8, ("right", "right"), True),
        "count_mismatch": ("latest", 1, (), 8, ("right", "right"), False),
        "migrating_conflict": ("latest", 1, (2,), 8, ("right", "left"), False),
    }
    mode, start, changes, pages, panels, wrong = cases[name]
    with TemporaryDirectory() as temp:
        db = Path(temp) / "catalog.db"
        with closing(sqlite3.connect(db)) as writer:
            if writer.execute("PRAGMA journal_mode=WAL").fetchone() != ("wal",):
                raise RuntimeError("fixture requires WAL")
            writer.executescript("""
                CREATE TABLE catalog_head(singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                                          revision INTEGER NOT NULL, expected_rows INTEGER NOT NULL);
                CREATE TABLE evidence(id TEXT NOT NULL PRIMARY KEY, edition TEXT NOT NULL,
                                      panel TEXT NOT NULL, summary TEXT NOT NULL, source TEXT NOT NULL);
            """)
            commit(writer, start, panels, wrong_page=wrong, expected=4 if name == "count_mismatch" else 3)
            writes = []

            class InterleavedAgent(SQLitePaperAgent):
                def _after_page(self, attempt, page):
                    if page == 1 and attempt <= len(changes):
                        revision = changes[attempt - 1]
                        commit(writer, revision, ("left", "right") if name == "migrating_conflict" else ("right", "right"))
                        writes.append({"after_page": page, "attempt": attempt, "committed_revision": revision})

            out = InterleavedAgent(db, max_pages=pages).answer(REQUEST, mode=mode)
            return {"case": name, "writes": writes, "result": out}


GOLD = {
    "stable_a": ("reviewed_claim_cited", 1, 1),
    "stable_b": ("reviewed_claim_cited", 2, 1),
    "as_of": ("reviewed_claim_cited", 1, 1),
    "latest_restart": ("reviewed_claim_cited", 2, 2),
    "latest_churn": ("stale_retry_exhausted", None, 2),
    "truncated": ("incomplete_catalog", None, 1),
    "conflict": ("reviewed_value_conflict", None, 1),
    "wrong_page": ("citation_locator_mismatch", None, 1),
    "count_mismatch": ("incomplete_catalog", None, 1),
    "migrating_conflict": ("reviewed_value_conflict", None, 2),
}


def replay():
    rows = [run_case(name) for name in GOLD]
    for row in rows:
        out = row["result"]
        if (out["reason"], out["released_revision"], len(out["attempts"])) != GOLD[row["case"]]:
            raise AssertionError((row["case"], out))
        if sum(t["released"] for t in out["attempts"]) != int(out["publication"] is not None):
            raise AssertionError("ambiguous release")
        if out["publication"] and out["publication"]["citations"][0]["source"] != TACL_URL:
            raise AssertionError("wrong released locator")
    return {"journal": "wal", "model_calls": 0, "rows": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--case", choices=tuple(GOLD))
    group.add_argument("--check", action="store_true")
    args = p.parse_args()
    result = canonical_json(run_case(args.case) if args.case else replay())
    if args.check:
        if result.encode() != (HERE / "report.json").read_bytes():
            raise ValueError("frozen replay mismatch")
        print("Ten SQLite WAL to paper Agent cases match.")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
