"""Run or replay the Go duration one-citation cardinality experiment."""
import argparse
from copy import deepcopy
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
from rag_foundation.one_source_answer import (LoopbackDurationClient, build_request, scoped_plan,
                                             validate_receipt)
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope

ARMS = ("legacy_max3", "strict_max1")
LOCK = HERE / "live.lock.json"
RECORD = HERE / "recorded-live.json"


def verify_lock():
    lock = json.loads(LOCK.read_bytes())
    if lock["server_flags"] != list(FLAGS) or any(
            sha(ROOT / name) != digest for name, digest in lock["inputs"].items()):
        raise ValueError("frozen setup changed")
    return sha(LOCK)


def plan(case, records):
    rows = [Record(cid, Scope.from_dict(records[cid]["scope"]), records[cid]["value"],
                   records[cid]["unit"], records[cid]["text"], records[cid]["source"])
            for cid in case["record_ids"]]
    index = _build_index(rows)
    scope = Scope.from_dict(case["scope"])
    result = scoped_plan(index, case["query"], scope)
    gold = case["expected"]
    if gold is None:
        if result["reason"] != "no_matching_scope" or result["ranking"] is not None or result["context"]:
            raise ValueError("missing-evidence control progressed beyond preflight")
    else:
        if result["status"] != "planned" or len(result["context"]) != 1:
            raise ValueError("expected a single packed reviewed excerpt")
        hit = result["context"][0]
        claim = index.claims[hit["chunk_id"]]
        if (hit != result["ranking"]["ranked_hits"][0] or index.scopes[hit["chunk_id"]] != scope
                or type(claim.value) is not int or type(gold["value"]) is not int
                or {"value": claim.value, "unit": claim.unit, "chunk_id": hit["chunk_id"],
                    "locator": hit["provenance"]["locator"]} != gold
                or hit["citation"] != gold["locator"]):
            raise ValueError("reviewed default or exact provenance changed")
    return result


def targets(req):
    return req["response_format"]["json_schema"]["schema"]["anyOf"][0]["properties"]["citations"]


def pair(query, context):
    left, right = (build_request(query, context, legacy=legacy) for legacy in (True, False))
    check = deepcopy(right)
    if targets(left)["maxItems"] != 3 or targets(check)["maxItems"] != 1:
        raise ValueError("cardinality treatment changed")
    targets(check)["maxItems"] = 3
    if left != check:
        raise ValueError("arms differ beyond maxItems")
    return dict(zip(ARMS, (left, right)))


def grade(gold, evaluated):
    raw = evaluated["raw_fields"] or {}
    correct_value = type(raw.get("value")) is int and raw["value"] == gold["value"]
    correct_unit = raw.get("unit") == gold["unit"]
    citations = evaluated["citations"]
    right_id = len(citations) == 1 and citations[0]["chunk_id"] == gold["chunk_id"]
    right_locator = len(citations) == 1 and citations[0]["locator"] == gold["locator"]
    return {"raw_value_matches": correct_value, "raw_unit_matches": correct_unit,
            "accepted_id_matches": right_id, "accepted_locator_matches": right_locator,
            "exact_pass": evaluated["status"] == "answered" and all((correct_value, correct_unit,
                                                                    right_id, right_locator))}


def run(*, client=None, previous=None, only=None):
    fixture = json.loads((HERE / "oracle.json").read_bytes())
    rows = []
    for pos, case in enumerate(fixture["cases"]):
        cid = case["id"]
        if only is not None and cid != only:
            continue
        outcome = plan(case, fixture["records"])
        arms = {}
        if client is not None or previous is not None:
            gold = case["expected"]
            context = outcome["context"]
            payloads = pair(case["query"], context) if gold is not None else {}
            for arm in (ARMS if pos % 2 == 0 else ARMS[::-1]):
                req = payloads.get(arm)
                wire = None if req is None else (client(req) if previous is None else previous[cid][arm]["wire"])
                if req is None:
                    evaluated, scored = {"status": "not_run", "reason": outcome["reason"]}, None
                else:
                    evaluated = validate_receipt(wire, context)
                    scored = grade(gold, evaluated)
                arms[arm] = {"request": req, "wire": wire, "evaluated": evaluated, "score": scored}
        rows.append({"case": cid, "plan": outcome, "arms": arms})
    if not rows:
        raise ValueError("unknown reviewed case")
    return rows


def summary(rows):
    summaries = {}
    for arm in ARMS:
        items = [row["arms"][arm] for row in rows]
        summaries[arm] = {"model_calls": sum(row["request"] is not None for row in items)}
        for name in ("answered", "invalid_response", "model_abstention", "transport_error", "not_run"):
            summaries[arm][name] = sum(row["evaluated"]["status"] == name for row in items)
        summaries[arm]["citation_cardinality"] = sum(row["evaluated"]["reason"] == "citation_cardinality" for row in items)
        for name in ("raw_value_matches", "raw_unit_matches", "accepted_id_matches",
                     "accepted_locator_matches", "exact_pass"):
            summaries[arm][name] = sum(row["score"][name] for row in items if row["score"] is not None)
    return summaries


def asset_pins():
    manifest = json.loads(ASSET_MANIFEST.read_bytes())
    return manifest, {"model": manifest["model"]["expected_sha256"], "server": manifest["runtime"]["server_sha256"]}


def capture(assets, freeze):
    manifest, hashes = asset_pins()
    model = (assets / manifest["model"]["filename"]).resolve()
    server = (assets / manifest["runtime"]["server_path"]).resolve()
    if {"model": sha(model), "server": sha(server)} != hashes:
        raise ValueError("local asset checksum mismatch")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="go-one-source.") as work:
        with tempfile.TemporaryFile(dir=work) as log:
            process = subprocess.Popen(
                [str(server), "--model", str(model), "--port", str(port), *FLAGS], cwd=work,
                env={"HOME": work, "XDG_CACHE_HOME": work, "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                stdout=log, stderr=log)
            try:
                ready(process, port)
                rows = run(client=LoopbackDurationClient(f"http://127.0.0.1:{port}"))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    return {"method": "actual-paired-local-cpu", "freeze_sha256": freeze, "assets": hashes,
            "server_returncode": process.returncode, "rows": rows, "summary": summary(rows)}


def audit(freeze):
    recorded = json.loads(RECORD.read_bytes())
    if (recorded["method"] != "actual-paired-local-cpu" or recorded["assets"] != asset_pins()[1]
            or recorded["freeze_sha256"] != freeze or recorded["server_returncode"] != 0
            or sha(RECORD) != (HERE / "recorded-live.sha256").read_text().strip()):
        raise ValueError("recorded run metadata or bytes changed")
    rows = run(previous={row["case"]: row["arms"] for row in recorded["rows"]})
    if rows != recorded["rows"] or summary(rows) != recorded["summary"]:
        raise ValueError("offline replay changed")
    return summary(rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--case")
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--assets", type=Path)
    args = cli.parse_args()
    freeze = verify_lock()
    result = (audit(freeze) if args.check else capture(args.assets, freeze) if args.assets else
              run(only=args.case))
    print(canonical_json(result), end="")


if __name__ == "__main__":
    main()
