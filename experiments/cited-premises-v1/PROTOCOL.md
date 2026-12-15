# Cited premise coverage: frozen diagnostic

Read the pinned MuSiQue schema A/B plan and redacted receipts in place.
Use all 12 saved outcomes; do not rerun a model. For positive members,
each annotated support ID is a separate required premise proxy. For negative
members, the remaining annotation is **not** a full required-premise
inventory: honor known benchmark insufficiency as a distinct reviewed state,
never infer sufficiency from the one leftover ID. Preserve historical
withheld/invalid outcomes; only originally accepted answers go to this gate.
Benchmark status is evaluation metadata, not a feature available in production.

In reviewed positive members, count separately: original application answers,
all required IDs packed, all required IDs cited, and coverage with zero extra
citations. Report the historical exact alias flag separately. We intentionally
do not reject additional in-pack citations when measuring coverage; their
support is unverified. Exact/no-extra is a diagnostic, not a new production
default, and exact matching can reject valid alternative evidence.

Use authored fixed controls for (1) two necessary premises covered, (2) one
alternative source preserved, (3) a valid distracting citation instead of a
premise, (4) a missing premise in the entire pack, (5) an out-of-pack ID,
(6) duplicate citations, (7) coverage with an unreviewed extra citation.
No claim of open-domain entailment, answer correctness or a new refusal.
