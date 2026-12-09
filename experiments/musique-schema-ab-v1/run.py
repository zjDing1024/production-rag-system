"""Matched, opt-in MuSiQue CPU decoding-contract diagnostic."""
import argparse
from collections import Counter
from copy import deepcopy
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
from dataset import ROOT, file_sha, load, paragraph_chunks, rank_member
from text_pilot import ASSET_MANIFEST, FLAGS, LoopbackDurationClient, assess, make_request, ready
from rag_foundation.corpus import canonical_json
from rag_foundation.generation import strict_json
from rag_foundation.scoped_pipeline import EligibleBM25, chunks_fingerprint

BASE = EXPS / "musique-gate-v1/receipt.json"
OLD = EXPS / "musique-e2e-v1/plan.json"
SALT = "musique-schema-ab-v1:"
NAMES = ("legacy", "branched")
INPUTS = (HERE / "run.py", HERE / "PROTOCOL.md", BASE, OLD, ASSET_MANIFEST,
          EXPS / "musique-full-paired-v1/dataset.py", EXPS / "musique-full-paired-v1/text_pilot.py",
          EXPS / "postgres-agent-transfer-v1/compare_live.py",
          ROOT / "src/rag_foundation/scoped_pipeline.py", ROOT / "src/rag_foundation/retrieval.py",
          ROOT / "src/rag_foundation/one_source_answer.py", ROOT / "src/rag_foundation/generation.py",
          ROOT / "src/rag_foundation/corpus.py")


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def locked_inputs():
    return {p.relative_to(ROOT).as_posix(): file_sha(p) for p in INPUTS}


def branched(request):
    modified = deepcopy(request)
    wrapper = modified["response_format"]["json_schema"]
    fields = wrapper["schema"]["properties"]
    ids = fields["citations"]["items"]["enum"]
    branches = []
    for answerable in (True, False):
        properties = {
            "answerable": {"const": answerable},
            "answer": {"type": "string" if answerable else "null"},
            "citations": {"type": "array", "items": {"enum": ids},
                          "minItems": 1 if answerable else 0, "maxItems": 5 if answerable else 0},
        }
        branches.append({"type": "object", "properties": properties,
                         "required": list(properties), "additionalProperties": False})
    wrapper["schema"] = {"anyOf": branches}
    return modified


def select(groups, reference, old_ids):
    trace = {r["ordinal"]: r for r in reference["rows"]}
    selected = {}
    for gid in sorted(set(reference["selection"]["selected_groups"]) - old_ids,
                      key=lambda x: (digest(SALT + x), x)):
        pos, neg = sorted(groups[gid], key=lambda m: not m.row["answerable"])
        p, n = trace[pos.ordinal], trace[neg.ordinal]
        if p["base_pack"] and n["base_pack"]:
            selected.setdefault(len(set(p["gold"]) & set(p["base_pack"])), (gid, pos, neg))
    return [selected[level] for level in range(3)]


def build(groups):
    reference = json.loads(BASE.read_bytes())
    old_ids = {r["pair"] for r in json.loads(OLD.read_bytes())}
    members = sorted((m for gid in reference["selection"]["selected_groups"] for m in groups[gid]),
                     key=lambda m: m.ordinal)
    corpus = [c for m in members for c in paragraph_chunks(m)]
    if chunks_fingerprint(corpus) != reference["index_sha256"]:
        raise ValueError("index drift")
    index = EligibleBM25(corpus)
    trace = {r["ordinal"]: r for r in reference["rows"]}
    jobs = []
    for level, (gid, pos, neg) in enumerate(select(groups, reference, old_ids)):
        for member in (pos, neg):
            ranked, packed = rank_member(index, member)
            row = trace[member.ordinal]
            for actual, source in (("ranked", "base"), ("packed", "base_pack")):
                if ranked[actual] != [member.namespaced(i) for i in row[source]]:
                    raise ValueError("frozen retrieval diverged")
            legacy, reverse = make_request(member.row["question"], packed)
            requests = dict(legacy=legacy, branched=branched(legacy))
            without = [{k: v for k, v in x.items() if k != "response_format"} for x in requests.values()]
            if without[0] != without[1]:
                raise AssertionError("A/B non-schema input differs")
            plan = {"pair": gid, "ordinal": member.ordinal, "positive": member is pos,
                    "positive_stratum": level, "packed": ranked["packed"],
                    "gold": sorted(member.namespaced(i) for i in row["gold"]),
                    "request_sha256": {k: digest(canonical_json(v)) for k, v in requests.items()},
                    "non_schema_sha256": digest(canonical_json(without[0])),
                    "order": list(NAMES if len(jobs) % 2 == 0 else reversed(NAMES))}
            jobs.append((plan, requests, reverse, set(member.ordered_ids()),
                         [pos.row["answer"], *pos.row["answer_aliases"]]))
    return jobs


def observe(wire, ids):
    result = {"finish": None, "object_parsed": False, "legacy_shape": False, "branch_shape": False}
    if wire["http_status"] != 200 or wire["body"] is None:
        return result
    try:
        choice, = strict_json(wire["body"])["choices"]
        finish = choice["finish_reason"]
        result["finish"] = finish if finish in ("stop", "length") else "other"
        obj = strict_json(choice["message"]["content"])
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError):
        return result
    result["object_parsed"] = type(obj) is dict
    if not result["object_parsed"] or set(obj) != {"answerable", "answer", "citations"}:
        return result
    declared, answer, cites = (obj[k] for k in ("answerable", "answer", "citations"))
    result["legacy_shape"] = (type(declared) is bool and (answer is None or type(answer) is str)
                              and type(cites) is list and len(cites) <= 5
                              and all(type(c) is str and c in ids for c in cites))
    result["branch_shape"] = result["legacy_shape"] and (
        (type(answer) is str and bool(cites)) if declared else (answer is None and not cites))
    return result


def inspect(job, arm, wire):
    plan, _, reverse, allowed, aliases = job
    grade = assess(wire, label=plan["positive"], aliases=aliases, positives=set(plan["gold"]),
                   reverse=reverse, eligible=allowed)
    return {"arm": arm, "ordinal": plan["ordinal"], "positive": plan["positive"],
            "positive_stratum": plan["positive_stratum"], "http_status": wire["http_status"],
            "response_sha256": digest(wire["body"]) if wire["body"] is not None else None,
            **observe(wire, reverse), **{k: v for k, v in grade.items() if k != "reason"}}


def summary(rows):
    metrics = ("object_parsed", "legacy_shape", "branch_shape", "alias_exact",
               "exact_support_set", "positive_fully_verified", "negative_clean_withheld",
               "negative_visible_payload")
    out = {}
    for arm in NAMES:
        items = [r for r in rows if r["arm"] == arm]
        out[arm] = {"calls": len(items), "statuses": dict(Counter(r["status"] for r in items)),
                    "finishes": dict(Counter(r["finish"] or "unobserved" for r in items))}
        for k in metrics:
            out[arm][k] = sum(bool(r[k]) for r in items if k != "alias_exact" or r["positive"])
    return out


def capture(assets, jobs):
    spec = json.loads(ASSET_MANIFEST.read_bytes())
    server = (assets / spec["runtime"]["server_path"]).resolve()
    model = (assets / spec["model"]["filename"]).resolve()
    hashes = {"server": file_sha(server), "model": file_sha(model)}
    if hashes != {"server": spec["runtime"]["server_sha256"], "model": spec["model"]["expected_sha256"]}:
        raise ValueError("pinned asset mismatch")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryFile() as log:
        proc = subprocess.Popen([str(server), "--model", str(model), "--port", str(port), *FLAGS],
                                cwd=home, env={"HOME": home, "XDG_CACHE_HOME": home,
                                               "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                                stdout=log, stderr=log)
        try:
            ready(proc, port)
            client = LoopbackDurationClient(f"http://127.0.0.1:{port}")
            rows = [inspect(job, arm, client(job[1][arm])) for job in jobs for arm in job[0]["order"]]
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=10)
    return {"assets": hashes, "plan_sha256": file_sha(HERE / "plan.json"),
            "lock_sha256": file_sha(HERE / "lock.json"), "rows": rows, "summary": summary(rows)}


def verify_receipt(receipt, plans):
    expected = [(p["ordinal"], arm, p["positive"], p["positive_stratum"])
                for p in plans for arm in p["order"]]
    actual = [(r["ordinal"], r["arm"], r["positive"], r["positive_stratum"]) for r in receipt["rows"]]
    if (expected != actual or receipt["summary"] != summary(receipt["rows"])
        or receipt["plan_sha256"] != file_sha(HERE / "plan.json")
        or receipt["lock_sha256"] != file_sha(HERE / "lock.json")):
        raise ValueError("receipt does not match frozen panel")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--assets", type=Path)
    args = parser.parse_args()
    if args.freeze:
        print(canonical_json(locked_inputs()), end="")
        return
    if locked_inputs() != json.loads((HERE / "lock.json").read_bytes()):
        raise ValueError("frozen inputs changed")
    if args.dataset is None:
        parser.error("--dataset is required for this mode")
    jobs = build(load(args.dataset))
    plans = [j[0] for j in jobs]
    if args.plan:
        print(canonical_json(plans), end="")
    elif plans != json.loads((HERE / "plan.json").read_bytes()):
        raise ValueError("reconstructed requests changed")
    elif args.check:
        verify_receipt(json.loads((HERE / "recorded.json").read_bytes()), plans)
        print("Two arms, frozen plan and redacted receipt agree")
    else:
        print(canonical_json(capture(args.assets, jobs)), end="")


if __name__ == "__main__":
    main()
