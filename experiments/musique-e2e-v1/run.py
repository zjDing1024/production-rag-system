"""Replay first-query context and capture redacted CPU citation diagnostics."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
EXPS = HERE.parent
sys.path.insert(0, str(EXPS / "musique-full-paired-v1"))
from dataset import ROOT, file_sha, load, paragraph_chunks
from text_pilot import ASSET_MANIFEST, FLAGS, LoopbackDurationClient, assess, make_request, ready
from rag_foundation.corpus import canonical_json
from rag_foundation.scoped_pipeline import EligibleBM25, chunks_fingerprint

BASE = EXPS / "musique-gate-v1/receipt.json"
INPUTS = (HERE / "run.py", HERE / "PROTOCOL.md", BASE, ASSET_MANIFEST,
          EXPS / "musique-full-paired-v1/live.lock.json",
          EXPS / "musique-full-paired-v1/text_pilot.py",
          EXPS / "musique-full-paired-v1/dataset.py",
          EXPS / "postgres-agent-transfer-v1/compare_live.py",
          ROOT / "src/rag_foundation/scoped_pipeline.py",
          ROOT / "src/rag_foundation/retrieval.py",
          ROOT / "src/rag_foundation/one_source_answer.py",
          ROOT / "src/rag_foundation/generation.py",
          ROOT / "src/rag_foundation/corpus.py")


def sha_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


def freeze():
    return {p.relative_to(ROOT).as_posix(): file_sha(p) for p in INPUTS}


def build(groups):
    ref = json.loads(BASE.read_bytes())
    ids = ref["selection"]["selected_groups"]
    members = [m for g in ids for m in groups[g]]
    members.sort(key=lambda m: m.ordinal)
    chunks = [c for m in members for c in paragraph_chunks(m)]
    if chunks_fingerprint(chunks) != ref["index_sha256"]:
        raise ValueError("shared index differs from baseline")
    lookup = {c.id: c for c in chunks}
    trace = {r["ordinal"]: r for r in ref["rows"]}
    strata = {}
    for g in sorted(ids, key=lambda g: (sha_text("musique-e2e-v1:" + g), g)):
        pos, neg = sorted(groups[g], key=lambda m: not m.row["answerable"])
        r = trace[pos.ordinal]
        if all(trace[m.ordinal]["base_pack"] for m in (pos, neg)):
            strata.setdefault(len(set(r["gold"]) & set(r["base_pack"])), (pos, neg))
    index = EligibleBM25(chunks)
    jobs = []
    for level in range(3):
        pos, neg = strata[level]
        for m in (pos, neg):
            allowed = set(m.ordered_ids())
            rank = [h.chunk.id for h in index.search(m.row["question"], 5, eligible_ids=allowed)]
            pack, size = [], 0
            for cid in rank:
                size += len(lookup[cid].text)
                if size > 6144:
                    break
                pack.append(cid)
            r = trace[m.ordinal]
            if (rank != [m.namespaced(i) for i in r["base"]] or
                pack != [m.namespaced(i) for i in r["base_pack"]] or not set(pack) <= allowed):
                raise ValueError("single-pass pack or allowlist changed")
            gold = {m.namespaced(i) for i in r["gold"]}
            control = [("original", pack, None)]
            if m is pos and level == 2:
                for name, supporting in (("drop_support", True), ("drop_distractor", False)):
                    drop = next(cid for cid in pack if (cid in gold) == supporting)
                    control.append((name, [cid for cid in pack if cid != drop], drop))
            for name, local_pack, drop in control:
                req, reverse = make_request(m.row["question"], [lookup[c] for c in local_pack])
                plan = dict(ordinal=m.ordinal, pair=m.row["id"], variant=name,
                            positive=m is pos, annotated_packed=len(gold & set(local_pack)),
                            ranked=rank, packed=local_pack, removed=drop,
                            gold=sorted(gold), packed_chars=sum(len(lookup[c].text) for c in local_pack),
                            request_sha256=sha_text(canonical_json(req)))
                jobs.append((plan, req, reverse, allowed, pos))
    return jobs


def grade_case(job, wire):
    p, _, reverse, allowed, pos = job
    grade = assess(wire, label=p["positive"],
                   aliases=[pos.row["answer"], *pos.row["answer_aliases"]],
                   positives=set(p["gold"]), reverse=reverse, eligible=allowed)
    if grade.get("reason") not in (None, "explicit_empty", "fields_or_types",
                                  "withheld_with_payload_or_nonnull_answer", "answer_or_packed_citations_invalid",
                                  "explicit_packed_ids"):
        grade["reason"] = "transport_or_parse_failure"
    return {**p, **grade, "http_status": wire["http_status"],
            "response_sha256": sha_text(wire["body"]) if wire["body"] is not None else None}


def summarize(rows):
    totals = Counter(r["status"] for r in rows)
    return {"calls": len(rows), "statuses": dict(totals),
            "complete_positive_full_pass": sum(r["positive_fully_verified"] and r["annotated_packed"] == 2 for r in rows),
            "negative_clean": sum(r["negative_clean_withheld"] for r in rows),
            "negative_payload": sum(r["negative_visible_payload"] for r in rows),
            "positive_exact_alias": sum(r["positive"] and r["alias_exact"] for r in rows)}


def capture(assets, jobs):
    spec = json.loads(ASSET_MANIFEST.read_bytes())
    server = (assets / spec["runtime"]["server_path"]).resolve()
    model = (assets / spec["model"]["filename"]).resolve()
    hashes = {"model": file_sha(model), "server": file_sha(server)}
    if hashes != {"model": spec["model"]["expected_sha256"], "server": spec["runtime"]["server_sha256"]}:
        raise ValueError("pinned CPU assets changed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as log:
        process = subprocess.Popen([str(server), "--model", str(model), "--port", str(port), *FLAGS],
                                   cwd=home, env={"HOME": home, "XDG_CACHE_HOME": home,
                                                  "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                                   stdout=log, stderr=log)
        try:
            ready(process, port)
            client = LoopbackDurationClient(f"http://127.0.0.1:{port}")
            rows = [grade_case(job, client(job[1])) for job in jobs]
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=10)
    return {"assets": hashes, "protocol_sha256": file_sha(HERE / "lock.json"),
            "summary": summarize(rows), "rows": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dataset", type=Path, required=True)
    modes = ap.add_mutually_exclusive_group(required=True)
    modes.add_argument("--freeze", action="store_true")
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--check", action="store_true")
    modes.add_argument("--assets", type=Path)
    args = ap.parse_args()
    if args.freeze:
        print(canonical_json(freeze()), end="")
        return
    if freeze() != json.loads((HERE / "lock.json").read_bytes()):
        raise ValueError("protocol changed")
    jobs = build(load(args.dataset))
    plans = [j[0] for j in jobs]
    if args.plan:
        print(canonical_json(plans), end="")
        return
    if plans != json.loads((HERE / "plan.json").read_bytes()):
        raise ValueError("frozen request inputs changed")
    if args.check:
        rec = json.loads((HERE / "recorded.json").read_bytes())
        for plan, row in zip(plans, rec["rows"], strict=True):
            if any(row[k] != v for k, v in plan.items()):
                raise ValueError("recorded request does not match baseline replay")
        if rec["summary"] != summarize(rec["rows"]) or rec["protocol_sha256"] != file_sha(HERE / "lock.json"):
            raise ValueError("redacted summary or lock mismatch")
        print("Frozen request plan and redacted capture agree")
    else:
        print(canonical_json(capture(args.assets, jobs)), end="")


if __name__ == "__main__":
    main()
