"""Compare citation membership with reviewed coverage, conflict and typed output.

All SQL is fixed and runs only in memory; no model output is executed.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "src")]
from fixtures import CASES, DOCS, QUERY, SCOPE  # noqa: E402
from rag_foundation.cited_premises import check_coverage  # noqa: E402
from rag_foundation.corpus import Chunk  # noqa: E402
from rag_foundation.retrieval import BM25  # noqa: E402


REQUIRED = {"version_introduction": ("release",), "requested_behavior": ("manual", "test")}


def sql_oracle():
    """Independently derive result shape from SQLite, not a source tag or gold label."""
    if sqlite3.sqlite_version_info < (3, 39, 0):
        raise RuntimeError("SQLite 3.39.0+ is required for the runtime oracle")
    db = sqlite3.connect(":memory:")
    try:
        db.executescript("CREATE TABLE lhs(value); CREATE TABLE rhs(other); INSERT INTO rhs VALUES (NULL);")
        full = db.execute("SELECT lhs.value FROM lhs FULL OUTER JOIN rhs ON 1=1").fetchall()
        left = db.execute("SELECT lhs.value FROM lhs LEFT JOIN rhs ON 1=1").fetchall()
    finally:
        db.close()
    return {"row_count": len(full), "rows": [list(x) for x in full]}, {"row_count": len(left), "rows": [list(x) for x in left]}


def matches(candidate, expected):
    # JSON preserves the type distinction between 1 and true; Python dict equality does not.
    return json.dumps(candidate, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True, allow_nan=False)


def to_chunk(cid):
    snippet, url, _, synthetic = DOCS[cid]
    # This hash describes the immutable local paraphrase, not bytes at the URL.
    return Chunk(cid, cid, cid, snippet, url or "synthetic://contrary",
                 sha256(snippet.encode("utf-8")).hexdigest(),
                 "synthetic" if synthetic else "original-summary", 0, len(snippet), 1, 1)


def in_scope_conflicts(ids):
    return sorted(cid for cid in ids if DOCS[cid][2:] == (SCOPE, True))


def evaluate():
    gold, other = sql_oracle()
    records = []
    for key, ids, k, citations, reply, target, _ in CASES:
        ranked = [hit.chunk.id for hit in BM25([to_chunk(cid) for cid in ids]).search(QUERY, k=k)]
        cov = check_coverage(REQUIRED, ranked, citations)
        membership = bool(citations) and set(citations) <= set(ranked) and len(citations) == len(set(citations))
        packed = in_scope_conflicts(ranked)
        catalog = in_scope_conflicts(ids)
        if packed:
            checked = "packed_conflict"
        elif cov.decision != "covered":
            checked = cov.decision
        elif cov.unreviewed_citations:
            checked = "unreviewed_extra"
        elif not matches(reply, gold):
            checked = "wrong_answer"
        else:
            checked = "accept"
        # This reference policy scans the full tiny reviewed fixture catalog. It
        # is not a scalable discovery or natural-language contradiction mechanism.
        full_inventory = "catalog_conflict" if catalog else checked
        records.append({
            "case": key, "indexed": list(ids), "top_k": k, "pack": ranked,
            "cited": list(citations), "answer": reply, "expected_accept": target,
            "packed_conflicts": packed, "catalog_conflicts": catalog,
            "membership": "accept" if membership else "not_in_pack",
            "packed_contract": checked, "catalog_contract": full_inventory,
        })
    def summarize(name):
        return {
            "accept": sum(row[name] == "accept" for row in records),
            "false_accept": sum(row[name] == "accept" and not row["expected_accept"] for row in records),
            "false_reject": sum(row[name] != "accept" and row["expected_accept"] for row in records),
        }
    return {
        "oracle": {"full": gold, "left": other},
        "cases": records,
        "summary": {name: summarize(name) for name in ("membership", "packed_contract", "catalog_contract")},
        "counts": {"rank_calls": len(records), "model_calls": 0, "catalog_items_examined": sum(len(row["indexed"]) for row in records)},
    }


def main():
    p = argparse.ArgumentParser()
    g = p.add_mutually_exclusive_group()
    g.add_argument("--case", choices=[x[0] for x in CASES])
    g.add_argument("--check", action="store_true")
    args = p.parse_args()
    report = evaluate()
    if args.check:
        reviews = {case[0]: case[-1] for case in CASES}
        if any(row["packed_contract"] != reviews[row["case"]] for row in report["cases"]):
            p.exit(1, "case review mismatch\n")
        if report != json.loads((HERE / "report.json").read_text(encoding="utf-8")):
            p.exit(1, "SQLite contract receipt mismatch\n")
        print("SQLite contract receipt verified")
    else:
        if args.case:
            report = next(row for row in report["cases"] if row["case"] == args.case)
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
