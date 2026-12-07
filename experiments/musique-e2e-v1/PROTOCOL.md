# Frozen single-query to CPU generation diagnostic

Use the 48 pairs from the pinned gate receipt, not the earlier 12-pair pilot.
From the positive members with nonempty baseline packets, choose one pair
per baseline packed annotated support count (0, 1, 2) by SHA-256 of
`musique-e2e-v1:` plus pair ID, ascending; choose before generation.
Replay body-only BM25 on the same shared index but member-local candidate
whitelist. Compare IDs to the committed first-pass trace. Keep original
baseline packets, without any new truncation, for all six members.
For the complete positive only, also remove its first ranked annotated
support, then in a separate call remove its first ranked non-support.
No refill and no reordering. Two manual diagnostic controls, not an oracle
used by the product. Passages differ in length and meaning, not a controlled
latency or general causal estimate.

Reuse the existing JSON contract, bounded loopback CPU client and failure
scorer. Wire fields are only question and opaque-ID excerpts, plus the same
schema/prompt, never group, label, answer aliases or support classification.
Each nonempty case gets one call, no retries. Count declared withholding,
visible payload and contract-invalid separately. Answer alias, exact kept
citation-set membership, and exact annotated two-support citation set are
different metrics. A benchmark-negative or ablated packet is not asserted
logically unanswerable; withholding is a diagnostic expectation. Publish
only IDs, grades, hashes and sizes, not benchmark/model texts. Report as an
8-call purposive panel, not a benchmark estimate or a new serving default.
