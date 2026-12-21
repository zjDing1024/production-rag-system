"""Check figure attribution on a frozen, structured evidence packet."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def evaluate(request, pack, candidate, *, bind_edition):
    relevant = {r["id"]: r for r in pack
                if (r["work"], r["figure"]) == (request["work"], request["figure"])}
    refs = candidate["citations"]
    values = candidate["values"]
    if not refs or any(ref not in relevant for ref in refs):
        return "invalid_citation"
    cited = [relevant[ref] for ref in refs]
    if bind_edition and (set(candidate["pages"]) != set(refs) or any(
            candidate["pages"][r["id"]] != r["pdf_page"] for r in cited)):
        return "wrong_locator"
    if request["facet"] == "purpose":
        if request["editions"]:
            return "unsupported_request"
        return "accept" if set(values) == {"general"} and all(r["purpose"] == values["general"] for r in cited) else "wrong_value"
    if request["facet"] != "side":
        return "unsupported_request"
    if not bind_edition:
        # Deliberately weak: same work and figure, with support for each
        # value somewhere among the citations, not necessarily the right edition.
        return ("accept" if values and set(values.values()) <= {r["side"] for r in cited}
                else "wrong_value")
    targets = set(request["editions"])
    if not targets:
        return "clarify"
    if not targets <= {r["edition"] for r in relevant.values()}:
        return "missing_target"
    if targets != {r["edition"] for r in cited}:
        return "wrong_artifact"
    if set(values) != targets or any(r["side"] != values[r["edition"]] for r in cited):
        return "wrong_value"
    return "accept"


def run():
    data = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    gold = json.loads((HERE / "gold.json").read_text(encoding="utf-8"))
    catalog = {r["id"]: r for r in data["evidence"]}
    report = {}
    for order in ("forward", "reverse"):
        entries = {}
        for c in data["cases"]:
            ids = c["pack"] if order == "forward" else c["pack"][::-1]
            pack = [catalog[i] for i in ids]
            entries[c["id"]] = {label: evaluate(c["request"], pack, c["candidate"],
                                                 bind_edition=enabled)
                                for label, enabled in (("figure_only", False), ("edition", True))}
        report[order] = {
            "cases": entries,
            "exact": {label: sum(row[label] == gold[i] for i, row in entries.items())
                      for label in ("figure_only", "edition")},
        }
    return {"case_count": len(gold), "model_calls": 0, "orders": report}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
