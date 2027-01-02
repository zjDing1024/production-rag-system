"""Small in-process structured-tool boundary; policy decides what to call next."""
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Outcome:
    value: Any = None
    error: str | None = None
    bytes_read: int = 0
    evidence: dict | None = None


@dataclass(frozen=True)
class Tool:
    validate: Callable
    execute: Callable
    max_bytes: int


class Dispatcher:
    """At most max_calls attempts, including protocol rejects, plus one stop row.

    Reserve a tool's maximum byte cost before invoking it. Handlers are trusted
    to honor the declared limit; no implicit retries or arbitrary tool discovery.
    """
    def __init__(self, request_id, run_id, tools, max_calls, max_bytes):
        if (not isinstance(request_id, str) or not 1 <= len(request_id) <= 128
                or not isinstance(run_id, str) or not 1 <= len(run_id) <= 128
                or type(max_calls) is not int
                or type(max_bytes) is not int or min(max_calls, max_bytes) < 0):
            raise ValueError("invalid dispatch contract")
        self.request_id, self.run_id = request_id, run_id
        self.tools = dict(tools)
        if any(not isinstance(name,str) or not 1 <= len(name) <= 64
               or not isinstance(spec,Tool) or type(spec.max_bytes) is not int
               or spec.max_bytes < 0 or not callable(spec.validate) or not callable(spec.execute)
               for name,spec in self.tools.items()):
            raise ValueError("invalid tool registry")
        self.max_calls, self.max_bytes = max_calls, max_bytes
        self.used = self.calls = 0
        self.trace = []
        self.stopped = None

    def call(self, name, args):
        if self.stopped:
            return Outcome(error=self.stopped)
        row = {"request_id": self.request_id, "run_id": self.run_id,
               "call_id": self.calls + 1, "tool": name if isinstance(name, str)
               and len(name) <= 64 else "<invalid>", "invoked": False}
        spec = self.tools.get(name) if isinstance(name, str) else None
        if self.calls >= self.max_calls:
            result = Outcome(error="budget")
            self.stopped = "budget"
        else:
            self.calls += 1
            if spec is None:
                result = Outcome(error="invalid_tool")
            else:
                try:
                    parsed = spec.validate(args)
                except (TypeError, ValueError):
                    result = Outcome(error="invalid_arguments")
                else:
                    if self.used + spec.max_bytes > self.max_bytes:
                        result = Outcome(error="budget")
                        self.stopped = "budget"
                    else:
                        row["invoked"] = True
                        try:
                            result = spec.execute(parsed)
                        except Exception:
                            self.stopped = "handler_failure"
                            result = Outcome(error="handler_failure")
                        if (not isinstance(result, Outcome)
                                or type(result.bytes_read) is not int
                                or not 0 <= result.bytes_read <= spec.max_bytes):
                            self.stopped = "handler_contract"
                            result = Outcome(error="handler_contract")
                        self.used += result.bytes_read
        row.update(error=result.error, bytes_read=result.bytes_read)
        if result.evidence is not None:
            row["evidence"] = result.evidence
        self.trace.append(row)
        return result
