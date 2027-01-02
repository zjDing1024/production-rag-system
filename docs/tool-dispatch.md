# Bounded structured tool dispatch

The status policy now calls a reusable typed execution interface, not an
arbitrary filesystem path. The allowlist maps a tool name to a validator,
handler and maximum byte cost; requests bind a request ID, execution/run ID
and monotonic call ordinal. A typed Outcome separates data, stable error code,
bytes read and evidence. Invalid tool or argument requests consume attempts but
never invoke a handler. Before invocation the dispatcher reserves the tool's
maximum cost against the remaining cumulative bytes; actual read bytes are
then charged. A denied call and every invoked call are recorded, with at most
one terminal budget row past the attempt limit. No retry is automatic; the status
policy alone re-reads on generation change. Unexpected handler failure or a
violated byte contract stops subsequent invocation; its partial physical
effects or bytes cannot be inferred. Tools must be trusted to honor their
declared bound, and validators must signal invalid arguments using TypeError
or ValueError; unexpected validator exceptions propagate rather than being
converted to a typed error. The file tool remains read-only. This is not an external
RPC/MCP server, timeout or hostile process isolation.

Design references: [MCP tools specification 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
distinguishes protocol request errors from execution errors and supports
structured schemas; [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
([MIT](https://github.com/modelcontextprotocol/python-sdk/blob/main/LICENSE))
documents structured output. We borrow the separation of validation,
execution and policy, not any implementation or protocol compatibility.
[OpenAI Agents SDK tools](https://openai.github.io/openai-agents-python/tools/)
documents explicit execution failure handling; no SDK imported.

```sh
python -I -S -B examples/review_tool_dispatch.py
PYTHONPATH=src python -B -m unittest discover -s tests -p test_tool_dispatch.py -v
```

A fixture-side independently specified expected answer and call sequence is
written before running, not derived from the worker trace. It checks input
hashes and exact expected call ordinal, request/run identity, invocation flag,
error, relative path, bytes and digest for the synthetic files. The previous
11 status replays retain their frozen gold. The new runner grades actual SQLite
sender/receiver records through the shared evaluator:

| Case | Trace rows | Bytes represented in submitted trace | Score |
| --- | ---: | ---: | ---: |
| Missing historical evaluation | 7 | 287 | 1 |
| Malformed historical evaluation | 7 | 288 | 1 |
| Malformed active progress | 3 | 105 | 1 |
| Call budget final pointer denied | 7 | 235 | 1 |
| Byte reservation budget | 2 | 52 | 1 |
| Unknown tool | 1 | 0 | 1 |
| Invalid arguments | 1 | 0 | 1 |
| Truncated recovered trace | 6 | 236 | 0 |
| Fabricated current status after byte stop | 2 | 52 | 0 |

The truncated negative control actually read 288 bytes; its submitted trace
represents only 236 bytes because the final pointer row was removed. The
trace is a claim under test, not an independent physical I/O meter.

Baseline at d1b1c8d: missing historical evaluation returned quartz 24/60,
training-only ETA 6–12 min; malformed historical evaluation discarded active
status, six reads and no last pointer check. Now both return verified active
status and no historical verdict **only** after the final pointer check, while
the malformed read carries an unreadable diagnostic in the receipt trace. An
invalid/malformed active source, path scope violations, oversize, exhausted
budget and unstable pointer still withhold the active claim. Recovery applies
only to unreadable optional historical evaluation, not malformed active reports
or arbitrary tool failures. No real experiment data, model calls, network or
forecast accuracy claims. These deterministic fixtures are not a blind test;
trace validation does not defend against a malicious worker forging evidence.
