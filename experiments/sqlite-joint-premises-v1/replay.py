"""Named, model-free two-premise CPython and SQLite attribution replay."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rag_foundation.corpus import canonical_json, digest
from rag_foundation.joint_evidence import JointEvidence, Premise
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope


def load_oracle():
    blob = (HERE / "oracle.json").read_bytes()
    if digest(blob) != (HERE / "oracle.sha256").read_text().strip():
        raise ValueError("frozen oracle bytes changed")
    return json.loads(blob)


def run_case(fixture, case):
    def term(row):
        return Premise(**{**row, "scope": Scope.from_dict(row["scope"])})
    records = fixture["records"]
    index = _build_index([
        Record(cid, Scope.from_dict(records[cid]["scope"]), records[cid]["value"],
               records[cid]["unit"], records[cid]["text"], records[cid]["source"])
        for cid in case["record_ids"]
    ])
    workflow = JointEvidence(index, tuple(term(row) for row in fixture["premises"]),
                             supported_mode=fixture["supported_mode"], context=term(fixture["context"]))
    decision = workflow.evaluate(case["mode"], case["candidate_assignment"])
    # This conclusion belongs only to this pre-reviewed fixed rule. Invalid or
    # incomplete evidence never returns a yes, no, default or implied state.
    answer = False if decision["proof_passed"] else None
    proof = {label: {key: row[key] for key in ("chunk_id", "locator")}
             for label, row in decision["premise_witnesses"].items()}
    observed = {**{key: decision[key] for key in ("status", "reason", "ranking_calls")},
                "answer": answer, "witnesses": proof}
    if (observed != case["expected"] or decision["model_calls"] != 0
            or (answer is not None and type(answer) is not bool)
            or any(hit["citation"] != hit["provenance"]["locator"] for hit in decision["packed"])):
        raise ValueError(f"frozen response, reason, or source attribution changed: {case['id']}")
    return {"case": case["id"], "question": case.get("question", fixture["question"]),
            "answer_can_enable_foreign_keys": answer, "decision": decision}


def run_all(fixture):
    rows = [run_case(fixture, case) for case in fixture["cases"]]
    return {"rows": rows, "admitted": sum(row["decision"]["proof_passed"] for row in rows),
            "stopped": sum(not row["decision"]["proof_passed"] for row in rows),
            "model_calls": sum(row["decision"]["model_calls"] for row in rows),
            "ranking_calls": sum(row["decision"]["ranking_calls"] for row in rows)}


def main():
    fixture = load_oracle()
    cases = {case["id"]: case for case in fixture["cases"]}
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--case", choices=tuple(cases))
    modes.add_argument("--check", action="store_true")
    args = cli.parse_args()
    rendered = canonical_json(run_case(fixture, cases[args.case]) if args.case else run_all(fixture))
    if args.check:
        if rendered.encode("utf-8") != (HERE / "report.json").read_bytes():
            raise ValueError("joint-premise replay does not byte-match the receipt")
        print("Six joint-premise cases match the captured offline report.")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
