# Freeze: Go duration and single-citation cardinality

Freeze three fresh Go 1.24.0 reviewed source facts (fallback-delay effective
value when zero, initialized DefaultTransport TLS handshake duration, and
the resolver config's built-in initial timeout before file overrides).
Each paired arm uses the identical fixed original question, typed scope,
reviewed catalog, top-1 real BM25, packed excerpt, prompt wording, settings,
and integer/unit/abstention schemas. The only request field changed is the
non-abstaining citation list's maxItems (3 vs 1); both require minItems 1.
The application always requires exactly one packed citation ID independent
of the schema. Both arms use the same locally resolved upstream locator.

For each of the three eligible requests, one wire request per arm,
alternating arm order, no retries. Remove the exact target chunk from two
catalogs while preserving the same query and other chunks. Both removed
controls must not rank or call a model. Use pinned public Qwen and llama.cpp
assets, 4 CPU threads, one slot, context 4096, temperature 0, seed 42,
max 512 generated tokens, loopback only. No user data and no paid services.

Record transport/schema/response rejection, model abstention, and preflight
stop separately. Prohibit bool and float as integers; zero is valid only for
a documented zero. Score independently valid raw number and raw unit by
exact expected pair, even when citation cardinality is invalid. Score
accepted citation ID and exact immutable locator separately. Exact pass
requires a contract-valid answer with all four; no conversion, no guessed
unit, no replacement or deduplication of rejected citations.

Top-1 makes only one citation ID available and its URL is resolved by the
application, so an ID/URL match tests wiring, not autonomous source choice.
No claim about multi-source in-range wrong citation, unseen facts, general
grounding, runtime defaults of arbitrary objects, durations in live Go
connections, speed or production reliability. This is an authored three-fact
paired pilot, not a sample of independent performance trials.
