"""Offline, deterministic citation scope replay. No model or network."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCOPE = ("title", "holding", "role")


def response(status, years=(), citations=()):
    return dict(status=status, years=sorted(set(years)), citations=sorted(set(citations)))


def key(row):
    return tuple(row[field] for field in SCOPE)


def manifest(catalog):
    groups = {}
    for record in catalog:
        groups.setdefault(key(record), set()).add(record["id"])
    return groups


def title_only(request, pack):
    for row in pack:
        if row["title"] == request["title"] and row["year"] is not None:
            return response("answer", [row["year"]], [row["id"]])
    return response("missing")


def scoped(request, pack, inventory):
    if any(request[field] is None for field in SCOPE):
        return response("clarify")
    scope = key(request)
    matches = {row["id"]: row for row in pack if key(row) == scope}
    # No completeness inference from retained results. Inventory is independently
    # frozen before omission; it is not a claim about all of history.
    expected = inventory.get(scope, set())
    if set(matches) != expected:
        return response("incomplete")
    if not matches:
        return response("missing")
    numeric = {row["year"] for row in matches.values() if row["year"] is not None}
    if not numeric:
        return response("source_unknown", citations=matches)
    numeric_witnesses = [i for i, row in matches.items() if row["year"] is not None]
    return response("conflict" if len(numeric) > 1 else "answer", numeric, numeric_witnesses)


def evaluate(catalog, cases, gold):
    inventory = manifest(catalog)
    report = {}
    for order, arranged in (("forward", catalog), ("reverse", catalog[::-1])):
        receipts = {}
        for case in cases:
            pack = [r for r in arranged if r["id"] not in case["omit"]]
            req = case["request"]
            predictions = dict(title_only=title_only(req, pack),
                               scoped=scoped(req, pack, inventory))
            receipts[case["id"]] = {
                name: {**observed, "exact": observed == gold[case["id"]]}
                for name, observed in predictions.items()
            }
        report[order] = dict(
            exact={name: sum(case[name]["exact"] for case in receipts.values())
                   for name in ("title_only", "scoped")},
            cases=receipts,
        )
    return dict(case_count=len(cases), model_calls=0, orders=report)


def run():
    data = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    gold = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
    return evaluate(data["catalog"], data["cases"], gold)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
