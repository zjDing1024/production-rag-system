"""Observe local effects independently of a worker's report.

The caller owns the trusted before snapshot, case contract and
sequential run boundary. A terminal row is optional for legacy delivery-only
cases; a refusal always requires one. Neither database is modified here.
"""
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import sqlite3
from typing import Callable


@dataclass(frozen=True)
class State:
    queue: tuple
    effects: tuple


def read(path, sql):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro",
                                 uri=True)) as db:
        return tuple(db.execute(sql))


def snapshot(sender, receiver):
    return State(read(sender, "SELECT key,body,attempts,receipt FROM releases "
                      "JOIN outbox USING(key) ORDER BY key"),
                 read(receiver, "SELECT key,body,receipt FROM effects ORDER BY receipt"))


def observe(sender, receiver, journal=None):
    rows = () if journal is None else read(
        journal, "SELECT run,request,decision FROM terminal ORDER BY run")
    return snapshot(sender, receiver), rows


@dataclass(frozen=True)
class Contract:
    run: str
    revision: int
    answer: dict | None
    evidence_matches: Callable[[dict], bool]
    request_body: str | None = None
    refusal_reason: str | None = None
    terminal_attempts: int = 1
    send_attempts: int = 1
    model_calls: int = 0


def _terminal(before_rows, rows, contract):
    if before_rows or len(rows) != 1:
        return None
    run, request, body = rows[0]
    if run != contract.run or request != contract.request_body:
        return None
    decision = json.loads(body)
    if (decision["request"] != contract.run or
            decision["model_calls"] != contract.model_calls or
            len(decision["attempts"]) != contract.terminal_attempts or
            decision["attempts"][-1]["reason"] != decision["reason"]):
        return None
    return decision


def verdict(before, after, contract, summary=None):
    """Return accepted/refused/failed reason; content contracts stay external."""
    prior, prior_rows = before
    current, rows = after
    try:
        decision = None
        if contract.request_body is not None or contract.refusal_reason is not None:
            if contract.request_body is None or prior.queue or prior.effects:
                return 0, "unexpected_store_change"
            decision = _terminal(prior_rows, rows, contract)
            if decision is None:
                return 0, "terminal_mismatch"
            if contract.refusal_reason is not None:
                if (decision["status"] == "stopped" and
                        decision["reason"] == contract.refusal_reason and
                        decision["publication"] is None and
                        decision["released_revision"] is None and
                        not any(a["released"] for a in decision["attempts"]) and
                        prior == current):
                    return 1, "refused"
                return 0, "refusal_mismatch"

        if prior == current:
            return 0, "stale_proof" if prior.effects or summary else "no_effect"
        if prior.queue or prior.effects or len(current.queue) != 1 or len(current.effects) != 1:
            return 0, "unexpected_store_change"
        key, body, attempts, receipt = current.queue[0]
        expected = hashlib.sha256(json.dumps(
            [contract.run, contract.revision], separators=(",", ":")).encode()).hexdigest()
        if (key != expected or current.effects[0] != (key, body, receipt) or
                attempts != contract.send_attempts or type(receipt) is not int):
            return 0, "delivery_mismatch"
        try:
            claim = json.loads(body)
        except (ValueError, TypeError):
            return 0, "malformed_claim"
        if decision is not None and (decision["status"] != "answered" or
                decision["released_revision"] != contract.revision or
                not decision["attempts"][-1]["released"] or
                any(a["released"] for a in decision["attempts"][:-1]) or
                decision["publication"] != claim):
            return 0, "delivery_mismatch"
        if not isinstance(claim, dict) or claim.get("answer") != contract.answer:
            return 0, "wrong_answer"
        if not contract.evidence_matches(claim):
            return 0, "wrong_evidence"
        return 1, "accepted"
    except (ValueError, KeyError, TypeError, IndexError):
        return 0, "malformed_proof"


def grade(before, observer, contract, summary=None):
    try:
        after = observer()
    except (OSError, sqlite3.Error):
        return None, "observer_error"
    return verdict(before, after, contract, summary)
