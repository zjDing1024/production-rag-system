"""Run a stock-library-only replay over the immutable 12 saved outcomes."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from rag_foundation.cited_premises import check_coverage  # noqa: E402

PINNED = {
    "plan.json": "9d6621c03acf15c5cf7abdbdf3259c60217444277fa49607610c6c56dad0e457",
    "recorded.json": "622426a706d4c050aaf93b8564e924a3efe0ae9785822681606a16a8aea671cc",
}


def read_verified(path, checksum):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError(f"frozen input changed: {path.name}")
    return json.loads(raw)


def controls():
    required = {"identity": ["S1", "S3"], "location": ["S2"]}
    pack = ["S1", "S2", "S3", "S4"]
    cases = (
        ("complete", pack, ["S1", "S2"], "covered"),
        ("alternative", pack, ["S3", "S2"], "covered"),
        ("distractor_substitution", pack, ["S1", "S4"], "missing_cited_premise"),
        ("missing_from_context", ["S1", "S4"], ["S1"], "missing_packed_premise"),
        ("out_of_pack", pack, ["S1", "S2", "S5"], "invalid_citations"),
        ("duplicate", pack, ["S1", "S1", "S2"], "invalid_citations"),
        ("unreviewed_extra", pack, ["S1", "S2", "S4"], "covered"),
    )
    results = {}
    for name, context, cited, expected in cases:
        outcome = check_coverage(required, context, cited)
        if outcome.decision != expected:
            raise ValueError(f"{name}: expected {expected}, got {outcome.decision}")
        if name == "unreviewed_extra" and outcome.unreviewed_citations != ("S4",):
            raise ValueError("failed to report unreviewed citation")
        results[name] = asdict(outcome)
    return results


def report():
    previous = HERE.parent / "musique-schema-ab-v1"
    plan, receipts = (read_verified(previous / fn, sha) for fn, sha in PINNED.items())
    by_id = {p["ordinal"]: p for p in plan}
    expected = {(p["ordinal"], arm) for p in plan for arm in ("legacy", "branched")}
    rows, observed = [], set()
    counts = {"legacy": Counter(), "branched": Counter()}
    for row in receipts["rows"]:
        key = row["ordinal"], row["arm"]
        if key in observed or key not in expected:
            raise ValueError("duplicate or unmatched receipt")
        observed.add(key)
        p = by_id[key[0]]
        positive = p["positive"]
        if positive != row["positive"]:
            raise ValueError("classification mismatches frozen plan")
        counters = counts[key[1]]
        counters["positive_packets" if positive else "insufficient_packets"] += 1
        packed = positive and set(p["gold"]) <= set(p["packed"])
        counters["positive_full_pack"] += int(packed)
        counters["model_withheld"] += int(row["status"] == "withheld")
        counters["invalid_response"] += int(row["status"] == "invalid_response")
        outcome = None
        if row["status"] == "answered":
            counters["accepted_before"] += 1
            counters["positive_accepted_before" if positive else "insufficient_accepted_before"] += 1
            outcome = check_coverage(
                {f"p{i+1}": [citation] for i, citation in enumerate(p["gold"])},
                p["packed"], row["accepted_citations"], reviewed_insufficient=not positive,
            )
            covered = outcome.decision == "covered"
            counters["positive_covered"] += int(covered)
            counters["positive_covered_no_extras"] += int(covered and not outcome.unreviewed_citations)
            counters["positive_covered_alias_exact"] += int(covered and row["alias_exact"])
            counters["insufficient_stopped_by_review_label"] += int(not positive)
        rows.append({
            "ordinal": key[0], "arm": key[1], "positive": positive,
            "historical_status": row["status"], "positive_full_pack": packed if positive else None,
            "positive_alias_exact": row["alias_exact"] if positive else None,
            "coverage": (asdict(outcome) if positive else {"decision": outcome.decision})
            if outcome else None,
        })
    if observed != expected:
        raise ValueError("receipt set is incomplete")
    return {"input_sha256": PINNED, "new_model_calls": 0, "rows": rows,
            "summary": counts, "authored_controls": controls()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    args = cli.parse_args()
    result = json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.check:
        if result != (HERE / "report.json").read_text(encoding="utf-8"):
            raise SystemExit("recorded replay differs")
        print("12 historical receipts and seven authored controls match")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
