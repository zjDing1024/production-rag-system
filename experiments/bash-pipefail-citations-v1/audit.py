"""Replay a fixed Bash/grep proof and optionally record local model attribution."""
import argparse
from itertools import product
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments/postgres-agent-transfer-v1")]

from compare_live import ASSET_MANIFEST, FLAGS, ready, sha
from rag_foundation.corpus import canonical_json
from rag_foundation.joint_evidence import JointEvidence, Premise
from rag_foundation.one_source_answer import LoopbackDurationClient
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope
from rag_foundation.structured_joint import build_request, score

LOCK = HERE / "live.lock.json"
RECORD = HERE / "recorded-live.json"


def freeze():
    locked = json.loads(LOCK.read_bytes())
    if locked["server_flags"] != list(FLAGS) or any(
            sha(ROOT / path) != digest for path, digest in locked["inputs"].items()):
        raise ValueError("frozen input bytes changed")
    return sha(LOCK)


def plan(fixture, case):
    def term(row):
        return Premise(**{**row, "scope": Scope.from_dict(row["scope"])})
    records = fixture["records"]
    index = _build_index([Record(cid, Scope.from_dict(records[cid]["scope"]), records[cid]["value"],
                                records[cid]["unit"], records[cid]["text"], records[cid]["source"])
                          for cid in case["record_ids"]])
    workflow = JointEvidence(index, tuple(term(row) for row in fixture["premises"]),
                             supported_mode=fixture["supported_mode"], context=term(fixture["context"]))
    result = workflow.evaluate(case["mode"], case["inspection_assignment"])
    if result["reason"] != case["expected_reason"] or result["ranking_calls"] != case["ranking_calls"]:
        raise ValueError("case diverged from frozen plan")
    gold = fixture["expected_roles"]
    exact = {role: x["chunk_id"] for role, x in result["premise_witnesses"].items()}
    if result["proof_passed"] and (exact != gold or any(
            row["locator"] != records[row["chunk_id"]]["source"] for row in result["premise_witnesses"].values())):
        raise ValueError("planned witness attribution changed")
    probe = case["supplied_numeric_probe"]
    return {"case": case["id"], "deterministic_answer": fixture["expected_number"] if result["proof_passed"] else None,
            "archive_provenance_by_packed_id": {
                hit["chunk_id"]: records[hit["chunk_id"]]["archive_provenance"]
                for hit in result["packed"] if "archive_provenance" in records[hit["chunk_id"]]
            },
            "independent_numeric_probe_matches": probe == fixture["expected_number"] if probe is not None else None,
            "decision": result}


def rotate(items, offset):
    return items[offset:] + items[:offset]


def exercise(fixture, rows, *, client=None, receipt=None):
    by_name = {row["case"]: row["decision"] for row in rows}
    contexts = by_name["both"]["packed"]
    text = {item["chunk_id"]: item["text"] for item in contexts}
    base = fixture["opaque_options"]
    if set(text) != set(base) or not by_name["both"]["proof_passed"]:
        raise ValueError("only the admitted positive may dispatch")
    # Separate planner IDs, all opaque. The model sees only id/text; never
    # role, required/optional, score, original order, reviewed values or URL.
    roles = tuple(fixture["expected_roles"])
    trials = []
    for source_pos, enum_pos in product(range(3), repeat=2):
        evidence_order = rotate(base, source_pos)
        enum_order = rotate(base, enum_pos)
        req = build_request(fixture["question"], [{"id": cid, "text": text[cid]} for cid in evidence_order],
                            roles, enum_order)
        ident = f"excerpt-{source_pos}-enum-{enum_pos}"
        wire = client(req) if receipt is None else receipt[ident]["wire"]
        grade = score(wire, fixture["expected_number"], fixture["expected_roles"], base)
        trials.append({"trial": ident, "request": req, "wire": wire, "score": grade})
    return trials


def report(trials):
    result = {"model_calls": len(trials)}
    for key in ("numeric_exact", "packed_membership", "roles_exact", "fully_verified"):
        result[key] = sum(trial["score"][key] for trial in trials)
    for label in ("answered", "model_abstention", "transport_error", "invalid_response"):
        result[label] = sum(trial["score"]["status"] == label for trial in trials)
    return result


def run_live(assets, locked_sha, fixture, rows):
    manifest = json.loads(ASSET_MANIFEST.read_bytes())
    model = (assets / manifest["model"]["filename"]).resolve()
    server = (assets / manifest["runtime"]["server_path"]).resolve()
    known = {"model": manifest["model"]["expected_sha256"], "server": manifest["runtime"]["server_sha256"]}
    if {"model": sha(model), "server": sha(server)} != known:
        raise ValueError("public CPU asset checksum mismatch")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="pipefail-citations.") as home:
        with tempfile.TemporaryFile(dir=home) as log:
            process = subprocess.Popen(
                [str(server), "--model", str(model), "--port", str(port), *FLAGS], cwd=home,
                env={"HOME": home, "XDG_CACHE_HOME": home, "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                stdout=log, stderr=log)
            try:
                ready(process, port)
                trials = exercise(fixture, rows, client=LoopbackDurationClient(f"http://127.0.0.1:{port}"))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    return {"method": "actual-local-cpu-proof-attribution", "assets": known, "freeze_sha256": locked_sha,
            "server_returncode": process.returncode, "trials": trials, "summary": report(trials)}


def check(locked_sha, fixture, rows):
    if (HERE / "plan.json").read_bytes() != canonical_json(rows).encode("utf-8"):
        raise ValueError("deterministic plans changed")
    receipt = json.loads(RECORD.read_bytes())
    manifest = json.loads(ASSET_MANIFEST.read_bytes())
    if (receipt["method"] != "actual-local-cpu-proof-attribution" or receipt["freeze_sha256"] != locked_sha
            or receipt["server_returncode"] != 0
            or receipt["assets"] != {"model": manifest["model"]["expected_sha256"],
                                     "server": manifest["runtime"]["server_sha256"]}
            or sha(RECORD) != (HERE / "recorded-live.sha256").read_text().strip()):
        raise ValueError("receipt metadata mismatch")
    result = exercise(fixture, rows, receipt={row["trial"]: row for row in receipt["trials"]})
    if result != receipt["trials"] or report(result) != receipt["summary"]:
        raise ValueError("model receipt does not reproduce")
    return {"deterministic_cases": len(rows), "deterministic_admitted": sum(r["decision"]["proof_passed"] for r in rows),
            "live_summary": report(result)}


def main():
    fixture = json.loads((HERE / "oracle.json").read_bytes())
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--case", choices=[case["id"] for case in fixture["cases"]])
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--assets", type=Path)
    args = cli.parse_args()
    locked_sha = freeze()
    rows = [plan(fixture, case) for case in fixture["cases"]]
    if args.assets:
        result = run_live(args.assets, locked_sha, fixture, rows)
    elif args.check:
        result = check(locked_sha, fixture, rows)
    elif args.case:
        result = next(r for r in rows if r["case"] == args.case)
    else:
        result = rows
    print(canonical_json(result), end="")


if __name__ == "__main__":
    main()
