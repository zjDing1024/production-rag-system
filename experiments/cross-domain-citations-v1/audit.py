"""Frozen three-domain named replay and explicit local-CPU execution."""
import argparse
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
from rag_foundation.typed_premises import IntegerContract, build_request, evaluate

LOCK = HERE / "live.lock.json"
RECORD = HERE / "recorded-live.json"


def freeze():
    raw = json.loads(LOCK.read_bytes())
    if raw["server_flags"] != list(FLAGS) or any(
            sha(ROOT / path) != digest for path, digest in raw["inputs"].items()):
        raise ValueError("frozen fixture or evaluator changed")
    return sha(LOCK)


def plan(domain, control):
    records = domain["records"]
    index = _build_index([Record(cid, Scope.from_dict(records[cid]["scope"]), records[cid]["value"],
                                records[cid]["unit"], records[cid]["text"], records[cid]["source"])
                          for cid in control["record_ids"]])

    def premise(row):
        return Premise(**{**row, "scope": Scope.from_dict(row["scope"])})

    mode = "registered_two_premise_question"
    policy = JointEvidence(index, tuple(premise(r) for r in domain["premises"]),
                           supported_mode=mode, context=premise(domain["context"]))
    out = policy.evaluate(mode, control["assignment"])
    if out["reason"] != control["expected_reason"]:
        raise ValueError("frozen control reason changed")
    if control["id"].startswith("drop-") and (out["ranking_calls"] or out["packed"]):
        raise ValueError("missing premise must stop before ranking")
    if control["id"] in ("eligible", "swap-roles") and len(out["packed"]) != 3:
        raise ValueError("both roles and the reviewed distractor must pack")
    if out["proof_passed"]:
        observed = {role: row["chunk_id"] for role, row in out["premise_witnesses"].items()}
        if observed != domain["reviewed"] or any(
            row["locator"] != records[row["chunk_id"]]["source"] for row in out["premise_witnesses"].values()
        ):
            raise ValueError("frozen evidence identity changed")
    return {"domain": domain["id"], "control": control["id"], "decision": out,
            "deterministic_answer": domain["expected"] if out["proof_passed"] else None,
            "supplied_correct_number": control["supplied_correct_number"]}


def plans(domains):
    rows = [plan(d, ctl) for d in domains for ctl in d["controls"]]
    for domain in domains:
        rows_by_control = {row["control"]: row for row in rows if row["domain"] == domain["id"]}
        if rows_by_control["eligible"]["decision"]["packed"] != rows_by_control["swap-roles"]["decision"]["packed"]:
            raise ValueError("swap must preserve the entire evidence pack")
    return rows


def exercise(domains, rows, *, client=None, receipt=None):
    ready_by_domain = {row["domain"]: row["decision"] for row in rows if row["control"] == "eligible"}
    trials = []
    for domain in domains:
        key = domain["id"]
        planned = ready_by_domain[key]
        if not planned["proof_passed"]:
            raise ValueError("refuse model dispatch before reviewed preflight")
        text = {row["chunk_id"]: row["text"] for row in planned["packed"]}
        contract = IntegerContract(**domain["contract"])
        req = build_request(domain["question"], [{"id": cid, "text": text[cid]} for cid in domain["display_order"]],
                            tuple(domain["reviewed"]), domain["enum_order"], contract)
        wire = client(req) if receipt is None else receipt[key]["wire"]
        score = evaluate(wire, contract=contract, expected=domain["expected"],
                         reviewed=domain["reviewed"], packed=text)
        trials.append({"domain": key, "request": req, "wire": wire, "score": score})
    return trials


def stats(trials):
    return {"model_calls": len(trials), **{
        key: sum(row["score"][key] for row in trials) for key in
        ("integer_exact", "unit_exact", "packed_citation_membership", "roles_exact", "fully_verified")
    }, **{key: sum(row["score"]["status"] == key for row in trials) for key in
          ("unverified_answer", "model_abstention", "transport_error", "invalid_response")}}


def asset_info():
    return json.loads(ASSET_MANIFEST.read_bytes())


def run_live(assets, lock_sha, domains, rows):
    manifest = asset_info()
    model = (assets / manifest["model"]["filename"]).resolve()
    server = (assets / manifest["runtime"]["server_path"]).resolve()
    expected = {"model": manifest["model"]["expected_sha256"], "server": manifest["runtime"]["server_sha256"]}
    if {"model": sha(model), "server": sha(server)} != expected:
        raise ValueError("public CPU asset hash mismatch")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="typed-premises.") as home:
        with tempfile.TemporaryFile(dir=home) as log:
            process = subprocess.Popen([str(server), "--model", str(model), "--port", str(port), *FLAGS],
                                       cwd=home, env={"HOME": home, "XDG_CACHE_HOME": home,
                                                     "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                                       stdout=log, stderr=log)
            try:
                ready(process, port)
                trials = exercise(domains, rows, client=LoopbackDurationClient(f"http://127.0.0.1:{port}"))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    return {"method": "actual-local-cpu", "assets": expected, "freeze_sha256": lock_sha,
            "server_returncode": process.returncode, "trials": trials, "summary": stats(trials)}


def check(lock_sha, domains, rows):
    if (HERE / "plan.json").read_bytes() != canonical_json(rows).encode("utf-8"):
        raise ValueError("frozen deterministic plan changed")
    receipt = json.loads(RECORD.read_bytes())
    manifest = asset_info()
    if (receipt["method"] != "actual-local-cpu" or receipt["freeze_sha256"] != lock_sha
            or receipt["server_returncode"] != 0
            or receipt["assets"] != {"model": manifest["model"]["expected_sha256"],
                                     "server": manifest["runtime"]["server_sha256"]}
            or sha(RECORD) != (HERE / "recorded-live.sha256").read_text().strip()):
        raise ValueError("recorded model metadata changed")
    replayed = exercise(domains, rows, receipt={row["domain"]: row for row in receipt["trials"]})
    if replayed != receipt["trials"] or stats(replayed) != receipt["summary"]:
        raise ValueError("recorded request, wire, or grading changed")
    return {"offline_cases": len(rows), "offline_admitted": sum(row["decision"]["proof_passed"] for row in rows),
            "live_summary": stats(replayed)}


def main():
    fixture = json.loads((HERE / "oracle.json").read_bytes())
    domains = fixture["domains"]
    cli = argparse.ArgumentParser(description=__doc__)
    arm = cli.add_mutually_exclusive_group(required=True)
    arm.add_argument("--case", choices=[domain["id"] for domain in domains])
    arm.add_argument("--plan", action="store_true")
    arm.add_argument("--check", action="store_true")
    arm.add_argument("--assets", type=Path)
    args = cli.parse_args()
    lock_sha = freeze()
    rows = plans(domains)
    if args.assets:
        value = run_live(args.assets, lock_sha, domains, rows)
    elif args.check:
        value = check(lock_sha, domains, rows)
    elif args.case:
        value = [r for r in rows if r["domain"] == args.case]
    else:
        value = rows
    print(canonical_json(value), end="")


if __name__ == "__main__":
    main()
