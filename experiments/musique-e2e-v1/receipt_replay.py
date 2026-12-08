"""Explain the frozen redacted MuSiQue receipt without recomputing requests."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
RECEIPT_SHA256 = "467fa6ca54171466b77bd37c85e712aadb9237d00d7aa6473e78549a69997c13"


def read_receipt(path=HERE / "recorded.json"):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != RECEIPT_SHA256:
        raise ValueError("redacted receipt does not match the frozen experiment")
    return json.loads(payload)


def explain(row):
    """Do not infer correctness or model intent from an application disposition."""
    if not row["positive"]:
        alias = "not_applicable"
    elif row["visible_answer"] is not True:
        alias = "not_graded"
    else:
        alias = "exact_match" if row["alias_exact"] else "no_exact_match"
    status = row["status"]
    if status == "invalid_response" and row["visible_answer"] is None:
        observation = "fields_unobserved"
    elif status == "invalid_response" and row["visible_answer"] and row["visible_citations"] is False:
        observation = "visible_uncited_answer"
    elif status == "withheld":
        observation = "explicit_empty"
    else:
        observation = row["reason"]
    return {
        "case": row["ordinal"], "variant": row["variant"],
        "benchmark": "answerable" if row["positive"] else "insufficient",
        "member_annotations_packed": row["annotated_packed"],
        "member_annotation_count": len(row["gold"]),
        "removed_id": row["removed"],
        "http_status": row["http_status"],
        "model_declared_answerable": row["declared_answerable"],
        "visible_answer": row["visible_answer"],
        "visible_citations": row["visible_citations"],
        "observation": observation,
        "alias_diagnostic": alias, "app_status": status,
        "accepted_citations": len(row["accepted_citations"]),
    }


def view(receipt, case=None):
    rows = [explain(r) for r in receipt["rows"] if case is None or r["ordinal"] == case]
    if not rows:
        raise ValueError(f"no recorded case {case}")
    return {
        "mode": "frozen_receipt_only", "new_model_calls": 0, "receipt_sha256": RECEIPT_SHA256,
        "shown_rows": len(rows), "app_status_counts": dict(Counter(r["app_status"] for r in rows)),
        "rows": rows,
    }


def format_text(report):
    def flag(value):
        return {None: "unobserved", True: "yes", False: "no"}[value]

    lines = [
        f"Frozen redacted receipt: {report['shown_rows']} row(s), 0 new model calls.",
        "Coverage counts this member's annotations, not evidence sufficiency.",
        "Case | Variant | Benchmark | Ann. packed | HTTP | Answer | Citations | Alias | App | Observation",
    ]
    for r in report["rows"]:
        lines.append(" | ".join(map(str, (
            r["case"], r["variant"], r["benchmark"],
            f"{r['member_annotations_packed']}/{r['member_annotation_count']}",
            r["http_status"], flag(r["visible_answer"]), flag(r["visible_citations"]),
            r["alias_diagnostic"], r["app_status"], r["observation"],
        ))))
    counts = ", ".join(f"{key}={n}" for key, n in sorted(report["app_status_counts"].items()))
    lines.append(f"App dispositions among shown rows: {counts}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=int, help="show all recorded variants of one member ordinal")
    parser.add_argument("--json", action="store_true", help="emit stable, redacted JSON")
    args = parser.parse_args()
    try:
        report = view(read_receipt(), case=args.case)
    except (ValueError, OSError) as err:
        print(f"replay: {err}", file=sys.stderr)
        return 1
    print(json.dumps(report, sort_keys=True, indent=2) if args.json else format_text(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
