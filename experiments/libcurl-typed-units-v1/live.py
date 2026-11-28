"""Paired libcurl duration experiment with exact offline replay."""
import argparse
import http.client
import json
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "experiments/postgres-agent-transfer-v1")]

from compare_live import ASSET_MANIFEST, FLAGS, adapter, ready, sha
from rag_foundation.corpus import canonical_json
from rag_foundation.generation import strict_json
from rag_foundation.provenance_pipeline import ProvenancePipeline
from rag_foundation.safe_document_agent import Record, _build_index
from rag_foundation.scope_gate import Scope

ARMS = ("free_form", "typed")
MAX_VALUE = 999_999_999
BARE = re.compile(r"(0|[1-9][0-9]{0,8})(?: (s|ms))?", re.ASCII)
RECORD = HERE / "recorded-live.json"
LOCK = HERE / "live.lock.json"


def verify_lock():
    lock = json.loads(LOCK.read_bytes())
    if lock["server_flags"] != list(FLAGS) or any(
            sha(ROOT / file) != digest for file, digest in lock["inputs"].items()):
        raise ValueError("frozen inputs or server flags changed")
    return sha(LOCK)


def prepare(case, records):
    rows = [Record(cid, Scope.from_dict(records[cid]["scope"]), records[cid]["value"],
                   records[cid]["unit"], records[cid]["text"], records[cid]["source"])
            for cid in case["record_ids"]]
    index = _build_index(rows)
    plan = ProvenancePipeline(index).answer(case["query"], Scope.from_dict(case["scope"]), k=1,
                                           context_characters=512, scope_gate=True, scan_limit=16)
    expected = case["expected"]
    if expected is None:
        if plan["reason"] != "no_matching_scope" or plan["ranking"] is not None or plan["context"]:
            raise ValueError("insufficient evidence did not stop before ranking")
    else:
        if plan["status"] != "planned" or len(plan["context"]) != 1:
            raise ValueError("expected exactly one planned excerpt")
        hit = plan["context"][0]
        claim = index.claims[hit["chunk_id"]]
        if (hit != plan["ranking"]["ranked_hits"][0] or
                hit["chunk_id"] != expected["chunk_id"] or hit["citation"] != expected["source_url"] or
                hit["provenance"]["source_url"] != expected["source_url"] or
                type(claim.value) is not int or type(expected["value"]) is not int or
                claim.value != expected["value"] or claim.unit != expected["unit"]):
            raise ValueError("ranked and packed reviewed evidence disagrees with frozen oracle")
    unscoped = index.bm25.search(case["query"], 1)
    return plan, unscoped[0].chunk.id if unscoped else None


def request(case, context, arm, previous):
    if arm not in ARMS:
        raise ValueError("unknown arm")
    ids = [c["chunk_id"] for c in context]
    payload = previous(case["query"], context)
    common = ("Answer only from the provided excerpts. Report the documented default in its own unit without "
              "conversion. The allowed exact unit labels are s and ms. If there is insufficient evidence "
              "abstain and cite nothing. Otherwise cite only the supplied evidence chunk ID. ")
    if arm == "free_form":
        instruction = ('Return JSON with answer, citations, abstain. For an answer, put only an ASCII integer, '
                       'one space and the exact unit in answer; for abstention use an empty answer.')
    else:
        instruction = ('Return JSON with value, unit, citations, abstain. For an answer, put the integer in value '
                       'and the exact unit in unit; for abstention put null in both fields.')
        schema = payload["response_format"]["json_schema"]["schema"]
        answer_branch, abstain_branch = schema["anyOf"]
        for branch, fields in ((answer_branch, {"value": {"type": "integer"},
                                                 "unit": {"type": "string", "enum": ["s", "ms"]}}),
                               (abstain_branch, {"value": {"const": None}, "unit": {"const": None}})):
            del branch["properties"]["answer"]
            branch["properties"].update(fields)
            branch["required"] = list(branch["properties"])
    payload["messages"][0]["content"] = common + instruction
    # Preserve identical context with the same enum in both arms.
    if ids != [case["expected"]["chunk_id"]]:
        raise ValueError("attempted unexpected wire context")
    return payload


def classify(wire, arm, plan, expected):
    assessment = {"status": None, "reason": None, "value": None, "unit": None,
                  "value_correct": False, "unit_correct": False, "citation_id_correct": False,
                  "source_url_correct": False, "exact_verified": False, "literal_citations": []}
    if wire is None:
        return {**assessment, "status": "deterministic_stop", "reason": plan["reason"]}
    if wire["status"] != 200:
        return {**assessment, "status": "transport_error", "reason": wire["reason"]}
    try:
        envelope = strict_json(wire["body"])
        choices = envelope["choices"]
        if len(choices) != 1 or choices[0]["finish_reason"] != "stop":
            raise ValueError("incomplete model completion")
        result = strict_json(choices[0]["message"]["content"])
        typed = arm == "typed"
        keys = {"citations", "abstain"} | ({"value", "unit"} if typed else {"answer"})
        if type(result) is not dict or set(result) != keys or type(result["abstain"]) is not bool:
            raise ValueError("wrong branch fields")
        cids = result["citations"]
        if type(cids) is not list:
            raise ValueError("citation must be a list")
        fields = (result["value"], result["unit"]) if typed else result["answer"]
        if result["abstain"]:
            if cids or fields != ((None, None) if typed else ""):
                raise ValueError("wrong abstention fields")
            return {**assessment, "status": "model_abstention", "reason": "model_declared_abstain"}
        locators = {hit["chunk_id"]: hit["provenance"]["locator"] for hit in plan["context"]}
        if len(cids) != 1 or type(cids[0]) is not str or cids[0] not in locators:
            raise ValueError("invalid or unpacked citation ID")
        if typed:
            value, unit = fields
            if type(value) is not int or not 0 <= value <= MAX_VALUE or unit not in ("s", "ms"):
                raise ValueError("wrong typed integer or unit enum")
            status = "answer"
        else:
            if type(fields) is not str or not fields.strip() or len(fields) > 4000:
                raise ValueError("wrong free-form answer field")
            fields.encode("utf-8")
            match = BARE.fullmatch(fields.strip())
            value, unit = (int(match[1]), match[2]) if match else (None, None)
            status = "answer" if value is not None and unit is not None else "answer_format_error"
        parts = [value == expected["value"], unit == expected["unit"],
                 cids[0] == expected["chunk_id"], locators[cids[0]] == expected["source_url"]]
        return {**assessment, "status": status, "reason": "parsed" if status == "answer" else "noncanonical_answer",
                "value": value, "unit": unit, "value_correct": parts[0], "unit_correct": parts[1],
                "citation_id_correct": parts[2], "source_url_correct": parts[3],
                "literal_citations": cids, "exact_verified": status == "answer" and all(parts)}
    except (ValueError, TypeError, IndexError, KeyError, RecursionError, UnicodeError) as error:
        return {**assessment, "status": "invalid_response", "reason": type(error).__name__}


def call(port, payload):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        conn.request("POST", "/v1/chat/completions", json.dumps(payload).encode("utf-8"),
                     {"Content-Type": "application/json"})
        res = conn.getresponse()
        raw = res.read(1_000_001)
        if len(raw) > 1_000_000:
            return {"status": res.status, "reason": "oversize", "body": None}
        try:
            body = raw.decode("utf-8")
        except UnicodeError:
            body = None
        return {"status": res.status, "reason": f"http_{res.status}", "body": body}
    except (OSError, http.client.HTTPException) as error:
        return {"status": None, "reason": type(error).__name__, "body": None}
    finally:
        conn.close()


def run(*, port=None, receipt=None):
    fixture = json.loads((HERE / "oracle.json").read_bytes())
    _, previous = adapter()
    rows = []
    for pos, case in enumerate(fixture["cases"]):
        plan, unscoped = prepare(case, fixture["records"])
        arms = {}
        if port is not None or receipt is not None:
            order = ARMS if pos % 2 == 0 else ARMS[::-1]
            for arm in order:
                payload, wire = None, None
                if case["expected"] is not None:
                    payload = request(case, plan["context"], arm, previous)
                    wire = call(port, payload) if receipt is None else receipt[case["id"]][arm]["wire"]
                    if wire is None:
                        raise ValueError("missing captured wire")
                arms[arm] = {"request": payload, "wire": wire,
                             "grade": classify(wire, arm, plan, case["expected"])}
        expected = case["expected"]
        key = case["scope"]["key"].split(".")[0]
        name_guess = "ms" if key.endswith("_MS") else "s"
        rows.append({"case": case["id"], "plan": plan, "separate_unscoped_top1": unscoped,
                     "name_only_unit": {"prediction": name_guess,
                                        "correct": name_guess == expected["unit"] if expected else None},
                     "arms": arms})
    return rows


def summary(rows):
    measured = {"name_only_unit_correct": sum(r["name_only_unit"]["correct"] is True for r in rows)}
    for arm in ARMS:
        items = [r["arms"][arm] for r in rows]
        grades = [r["grade"] for r in items]
        measured[arm] = {"model_calls": sum(r["request"] is not None for r in items)}
        for status in ("answer", "answer_format_error", "model_abstention", "transport_error",
                       "invalid_response", "deterministic_stop"):
            measured[arm][status] = sum(g["status"] == status for g in grades)
        for metric in ("value_correct", "unit_correct", "citation_id_correct",
                       "source_url_correct", "exact_verified"):
            measured[arm][metric] = sum(g[metric] for g in grades)
    return measured


def capture(assets, freeze):
    pins = json.loads(ASSET_MANIFEST.read_bytes())
    model, server = ((assets / pins["model"]["filename"]).resolve(),
                     (assets / pins["runtime"]["server_path"]).resolve())
    shas = {"model": sha(model), "server": sha(server)}
    if shas != {"model": pins["model"]["expected_sha256"], "server": pins["runtime"]["server_sha256"]}:
        raise ValueError("asset fingerprint mismatch")
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="curl-local-cpu.") as home:
        with tempfile.TemporaryFile(dir=home) as log:
            process = subprocess.Popen(
                [str(server), "--model", str(model), "--port", str(port), *FLAGS], cwd=home,
                env={"HOME": home, "XDG_CACHE_HOME": home, "HF_HUB_OFFLINE": "1", "LANG": "C.UTF-8"},
                stdout=log, stderr=log)
            try:
                ready(process, port)
                rows = run(port=port)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
    return {"method": "actual-paired-local-cpu", "freeze_sha256": freeze, "asset_sha256": shas,
            "server_returncode": process.returncode, "rows": rows, "summary": summary(rows)}


def check(freeze):
    raw = json.loads(RECORD.read_bytes())
    pins = json.loads(ASSET_MANIFEST.read_bytes())
    if (raw["method"] != "actual-paired-local-cpu" or raw["server_returncode"] != 0 or
        raw["asset_sha256"] != {"model": pins["model"]["expected_sha256"],
                                "server": pins["runtime"]["server_sha256"]} or
        raw["freeze_sha256"] != freeze or sha(RECORD) != (HERE / "recorded-live.sha256").read_text().strip()):
        raise ValueError("CPU receipt metadata or digest mismatch")
    history = {r["case"]: r["arms"] for r in raw["rows"]}
    rows = run(receipt=history)
    if rows != raw["rows"] or summary(rows) != raw["summary"]:
        raise ValueError("CPU receipt replay mismatch")
    return summary(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--assets", type=Path)
    args = parser.parse_args()
    freeze = verify_lock()
    result = run() if args.plan else check(freeze) if args.check else capture(args.assets, freeze)
    print(canonical_json(result), end="")


if __name__ == "__main__":
    main()
