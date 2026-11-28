# Frozen libcurl typed-duration comparison

Use the same reviewed libcurl 8.12.1 document summaries, original question,
trusted scope selection, full-index-statistics real BM25 top 1 and exact
packed excerpt for both arms. Five options can answer; two paired
negative cases remove only the matching millisecond record, retaining the seconds counterpart
to the millisecond question. Both arms must stop these before ranking
or inference. Not seeing the source is different from disproving a fact.

Use the existing branched JSON citation contract for the baseline; the
answer branch asks for a single string consisting of an ASCII integer,
one ASCII space and the option's documented unit, exactly `s` or `ms`.
The typed answer branch requires JSON integer `value` and `unit` enum
`[s, ms]`. Both see the same two unit labels, ask not to convert, use the
same source text and exact top-1 citation enum, and retain an explicit
abstention branch. The intervention bundles shape and prompt wording;
it does not isolate either cause. Request each of the five eligible
cases once per arm, with alternating order, no retries. Use existing
checked assets, four CPU threads, one slot, context 4096, temperature 0,
seed 42 and at most 512 generated tokens. No networked Agent tools or
new product defaults.

Score strict validity, model abstention, transport/invalid response and
deterministic stop separately. For valid nonabstaining baseline answers,
accept only a full trimmed ASCII canonical nonnegative integer (at most
nine digits), a single space and the unit. Diagnose a bare numeric answer
separately from its missing unit; do not infer a unit. Invalid answer format
does not imply refusal. Compare number, unit, exact citation ID and trusted
locator separately, and require all four plus the output contract for an
exact pass. Do not convert equivalent units. Reject bool, float, quotes
around typed numbers, bad unit, duplicates and non-member citations. Scope
eligibility comes only from the reviewed catalog, not the model or answer.
A member citation only states provenance; this adjudication is limited to
an externally reviewed single-value fact, not semantic entailment.

The name-only rule predicts `ms` iff the option name ends in `_MS`, else
`s`. Evaluate its unit labels without excerpts and report separately from
evidence support, correct value or answering. Names leak the unit on this
set; no generalization, latency, medical/security, or production claim.
No libcurl runtime/API calls are made. No network or model weights in CI.
