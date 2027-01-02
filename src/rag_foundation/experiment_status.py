"""Bounded read-only status tools for a trusted published-generation workspace."""
import hashlib
import json
import re
from pathlib import Path
from fractions import Fraction
from math import ceil
from dataclasses import dataclass
from .tool_dispatch import Dispatcher, Tool, Outcome

MAX_BYTES = 8192
MAX_READS = 14
ID = re.compile(r"[a-z0-9-]{1,48}\Z")


class SourceError(Exception):
    pass


@dataclass(frozen=True)
class ReadArgs:
    generation: str | None
    kind: str


def validate_read(args):
    if not isinstance(args, dict) or set(args) != {"generation", "kind"}:
        raise ValueError("invalid arguments")
    generation, kind = args["generation"], args["kind"]
    if kind == "active" and generation is None:
        return ReadArgs(generation, kind)
    if (isinstance(generation, str) and ID.fullmatch(generation)
            and isinstance(kind, str) and kind in {"manifest", "progress", "evaluation"}):
        return ReadArgs(generation, kind)
    raise ValueError("scope")


class Tools:
    def __init__(self, root, request_id="status-request", run_id="status-run",
                 max_calls=MAX_READS, max_bytes=MAX_READS*(MAX_BYTES+1)):
        self.root = Path(root).resolve()
        self.trace = []
        self.dispatcher = Dispatcher(request_id, run_id, {
            "read_status": Tool(validate_read, self._read, MAX_BYTES+1)
        }, max_calls, max_bytes)

    def read(self, generation, kind):
        result = self.dispatcher.call("read_status", {"generation": generation, "kind": kind})
        if result.error:
            raise SourceError(result.error)
        return result.value

    def _read(self, args):
        relative = "active.json" if args.generation is None else f"{args.generation}/{args.kind}.json"
        path = self.root / relative
        row = {"path": relative, "status": "error"}
        self.trace.append(row)
        size = 0

        def failed(error):
            return Outcome(error=error, bytes_read=size, evidence=dict(row))

        try:
            if path.resolve() != path or not path.resolve().is_relative_to(self.root):
                return failed("scope")
            if not path.is_file():
                if not path.exists():
                    row["status"] = "missing"
                    return Outcome(evidence=dict(row))
                return failed("not_file")
            with path.open("rb") as handle:
                raw = handle.read(MAX_BYTES + 1)
            size = len(raw)
            if size > MAX_BYTES:
                return failed("oversize")
            row.update(sha256=hashlib.sha256(raw).hexdigest(), bytes=size)
            value = json.loads(raw)
            row.update(status="ok")
            return Outcome(value=value, bytes_read=size, evidence=dict(row))
        except (OSError, ValueError, RuntimeError):
            return failed("unreadable")


def is_int(value):
    return type(value) is int


def pointer(value):
    if (not isinstance(value, dict) or not isinstance(value.get("active"), str)
            or not ID.fullmatch(value["active"])
            or not is_int(value.get("epoch")) or value["epoch"] < 1
            or (value.get("historical") is not None and
                (not isinstance(value["historical"], str) or not ID.fullmatch(value["historical"])))):
        raise SourceError("invalid_pointer")
    return value


def manifest(value, generation):
    if (not isinstance(value, dict) or value.get("generation") != generation
            or not isinstance(value.get("run"), str) or not ID.fullmatch(value["run"])
            or not is_int(value.get("total")) or not 1 <= value["total"] <= 1_000_000):
        raise SourceError("invalid_manifest")
    return value


def evaluation(value, m, now):
    if value is None:
        return "unverified"
    if (not isinstance(value, dict) or value.get("run") != m["run"]
            or value.get("generation") != m["generation"]
            or value.get("completed") != m["total"]
            or not is_int(value.get("completed"))
            or value.get("gate") != "fixture-final"
            or value.get("outcome") not in ("passed", "failed")
            or not is_int(value.get("minute")) or not 0 <= value["minute"] <= now):
        return "unverified"
    return value["outcome"]


def current(tools, generation, now):
    m = manifest(tools.read(generation, "manifest"), generation)
    p = tools.read(generation, "progress")
    e = tools.read(generation, "evaluation")
    if (not isinstance(p, dict) or p.get("generation") != generation
            or p.get("run") != m["run"] or not isinstance(p.get("samples"), list)
            or not 1 <= len(p["samples"]) <= 100):
        raise SourceError("invalid_progress")
    samples = p["samples"]
    if any(not isinstance(s, list) or len(s) != 2 or not all(is_int(x) for x in s)
           or not (0 <= s[0] <= now and 0 <= s[1] <= m["total"]) for s in samples):
        raise SourceError("invalid_sample")
    if any(a[0] >= b[0] for a, b in zip(samples, samples[1:])):
        raise SourceError("invalid_time")
    t, n = samples[-1]
    eta = None
    if n == m["total"]:
        reason = "training_complete"
    elif now - t > 5:
        reason = "stale"
    elif any(a[1] > b[1] for a, b in zip(samples, samples[1:])):
        reason = "reset"
    elif len(samples) < 3:
        reason = "insufficient"
    else:
        rates = [Fraction(b[1]-a[1], b[0]-a[0]) for a, b in zip(samples[-3:], samples[-2:])]
        if min(rates) <= 0:
            reason = "no_progress"
        else:
            eta = [ceil((m["total"]-n)/max(rates)), ceil((m["total"]-n)/min(rates))]
            reason = "recent_rates"
    return {"run": m["run"], "generation": generation, "completed": n, "total": m["total"],
            "last_progress_minute": t, "training_eta_minutes": eta, "eta_reason": reason,
            "evaluation": evaluation(e, m, now) if n == m["total"] and isinstance(e, dict)
            and is_int(e.get("minute")) and e["minute"] >= t else "unverified"}


def historical(tools, generation, now):
    if generation is None:
        return None
    m = manifest(tools.read(generation, "manifest"), generation)
    try:
        e = tools.read(generation, "evaluation")
    except SourceError as exc:
        if str(exc) != "unreadable":
            raise
        return None
    outcome = evaluation(e, m, now)
    if outcome == "unverified":
        return None
    return {"run": m["run"], "generation": generation, "evaluated_minute": e["minute"],
            "evaluation": outcome}


def status(tools, now):
    """Read at most two generations; published generations must be immutable."""
    if not is_int(now) or now < 0:
        raise ValueError("invalid as-of minute")
    for _ in range(2):
        try:
            p = pointer(tools.read(None, "active"))
            active = current(tools, p["active"], now)
            history = historical(tools, p.get("historical"), now)
            if pointer(tools.read(None, "active")) == p:
                return {"as_of_minute": now, "active": active, "historical": history, "reason": "verified"}
        except SourceError:
            return {"as_of_minute": now, "active": None, "historical": None, "reason": "source_unverified"}
    return {"as_of_minute": now, "active": None, "historical": None, "reason": "unstable_pointer"}
