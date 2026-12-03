"""One shared BM25 index, natural and reviewed three-slot paired packets."""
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
from rag_foundation.context_pair import trace_contexts
from rag_foundation.corpus import Chunk, build_chunks, canonical_json, digest, load_corpus
from rag_foundation.one_source_answer import LoopbackDurationClient
from rag_foundation.retrieval import BM25
from rag_foundation.scoped_pipeline import chunks_fingerprint
from rag_foundation.typed_premises import IntegerContract, build_request, evaluate

ARMS = ("natural", "oracle")
LOCK = HERE / "live.lock.json"
RECORD = HERE / "recorded-live.json"


def freeze():
    bound = json.loads(LOCK.read_bytes())
    if bound["server_flags"] != list(FLAGS) or any(
            sha(ROOT / path) != hexsum for path, hexsum in bound["inputs"].items()):
        raise ValueError("frozen fixture changed")
    return sha(LOCK)


def plans(fixture):
    background = build_chunks(load_corpus(ROOT), fixture["chunk_words"], fixture["chunk_overlap"])
    docs = [Chunk(cid, cid, row["family"], row["text"], row["source"], digest(row["text"].encode()),
                  "MIT", 0, len(row["text"]), 1, 1) for cid, row in fixture["records"].items()]
    chunks = background + docs
    bm25 = BM25(chunks)
    out = []
    for q in fixture["questions"]:
        trace = trace_contexts(bm25, q["question"], tuple(q["reviewed"].values()),
                               char_budget=fixture["char_budget"], length_slack=fixture["length_slack"])
        out.append({"case": q["id"], **trace})
    return {"index_sha256": chunks_fingerprint(chunks), "flask_chunks": len(background),
            "fixture_chunks": len(docs), "rows": out}


def short_id(question_id, chunk_id):
    return digest(f"{question_id}|{chunk_id}".encode())[:8]


def exercise(fixture, traces, *, client=None, receipt=None):
    rows = []
    for i, q in enumerate(fixture["questions"]):
        result = traces["rows"][i]
        if not result["comparison_ready"]:
            raise ValueError(f'{q["id"]}: {result["reason"]}; no padded or unmatched model calls')
        gold = {role: short_id(q["id"], cid) for role, cid in q["reviewed"].items()}
        contract = IntegerContract(**q["contract"])
        row = {"case": q["id"], "arms": {}}
        for arm in (ARMS if i % 2 == 0 else ARMS[::-1]):
            rows_for_arm = result[arm]
            packed = [{"id": short_id(q["id"], item["id"]), "text": item["text"]} for item in rows_for_arm]
            packed_ids = sorted(p["id"] for p in packed)
            if len(set(packed_ids) | set(gold.values())) != len(
                {item["id"] for item in rows_for_arm} | set(q["reviewed"].values())
            ):
                raise ValueError("opaque ID collision")
            req = build_request(q["question"], packed, tuple(gold), packed_ids, contract)
            wire = client(req) if receipt is None else receipt[q["id"]][arm]["wire"]
            grade = evaluate(wire, contract=contract, expected=q["expected"], reviewed=gold, packed=packed_ids)
            row["arms"][arm] = {"request": req, "wire": wire, "grade": grade}
        rows.append(row)
    return rows


def summary(rows):
    return {arm: {"model_calls": len(rows),
                  **{key: sum(row["arms"][arm]["grade"][key] for row in rows) for key in
                     ("integer_exact", "unit_exact", "packed_citation_membership", "roles_exact", "fully_verified")},
                  **{kind: sum(row["arms"][arm]["grade"]["status"] == kind for row in rows) for kind in
                     ("model_abstention", "invalid_response", "transport_error", "unverified_answer")}}
            for arm in ARMS}


def pins():
    spec = json.loads(ASSET_MANIFEST.read_bytes())
    return spec, {"model": spec["model"]["expected_sha256"], "server": spec["runtime"]["server_sha256"]}


def run_live(assets, lock_sha, fixture, traces):
    spec, known = pins()
    model = (assets / spec["model"]["filename"]).resolve()
    server = (assets / spec["runtime"]["server_path"]).resolve()
    if {"model": sha(model), "server": sha(server)} != known:
        raise ValueError("CPU asset fingerprint mismatch")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="shared-index.") as home:
        with tempfile.TemporaryFile(dir=home) as log:
            process = subprocess.Popen([str(server), "--model", str(model), "--port", str(port), *FLAGS],
                                       cwd=home, env={"HOME": home, "XDG_CACHE_HOME": home,
                                                     "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                                       stdout=log, stderr=log)
            try:
                ready(process, port)
                rows = exercise(fixture, traces, client=LoopbackDurationClient(f"http://127.0.0.1:{port}"))
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    return {"method": "actual-paired-local-cpu", "assets": known, "freeze_sha256": lock_sha,
            "server_returncode": process.returncode, "rows": rows, "summary": summary(rows)}


def check(lock_sha, fixture, traces):
    if (HERE / "plan.json").read_bytes() != canonical_json(traces).encode("utf-8"):
        raise ValueError("shared-index plan differs from frozen receipt")
    receipt = json.loads(RECORD.read_bytes())
    if (receipt["method"] != "actual-paired-local-cpu" or receipt["freeze_sha256"] != lock_sha
            or receipt["assets"] != pins()[1] or receipt["server_returncode"] != 0
            or sha(RECORD) != (HERE / "recorded-live.sha256").read_text().strip()):
        raise ValueError("recorded metadata changed")
    rows = exercise(fixture, traces, receipt={row["case"]: row["arms"] for row in receipt["rows"]})
    if rows != receipt["rows"] or summary(rows) != receipt["summary"]:
        raise ValueError("paired CPU wire/grading replay differs")
    return {"shared_index_sha256": traces["index_sha256"], "summary": summary(rows)}


def main():
    fixture = json.loads((HERE / "oracle.json").read_bytes())
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--case", choices=[q["id"] for q in fixture["questions"]])
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--assets", type=Path)
    args = cli.parse_args()
    freeze_sha = freeze()
    traced = plans(fixture)
    result = (check(freeze_sha, fixture, traced) if args.check else
              run_live(args.assets, freeze_sha, fixture, traced) if args.assets else
              next(row for row in traced["rows"] if row["case"] == args.case) if args.case else traced)
    print(canonical_json(result), end="")


if __name__ == "__main__":
    main()
