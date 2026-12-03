# Shared-corpus natural vs reviewed evidence packet

One in-memory BM25 index serves both ordinary question texts. It contains
eight original concise source summaries (four required rules and four close
distractors) alongside the existing six approved Flask documents rechunked at
36 words with nine-word overlap. The Flask passages are mostly background;
this is a curated mixed-document index, not a broad retrieval benchmark.

Trace required evidence in the corpus/index, full BM25 lexical rank,
ordinary top three, and the natural packed three slots. Pair the natural
packet with a reviewed counterfactual: fill missing required slots by
replacing the lowest ranked non-required entries only; keep the rest in place.
If a required rule is not indexed, the natural packet has fewer than three
slots, or either context fails the 900-char cap or the paired length differs
by more than 180 chars, fail the pair rather than pad it or proceed.
An already complete natural packet is an exact same-packet negative control.
The cap and tolerance are measured in excerpt characters, not equal tokens.

One model call per arm per case, alternating arm order across two questions,
no retries, free pinned local CPU model. Both arms share the exact question,
sampling, system instructions and typed answer/citation schema construction;
only packed text, opaque IDs and their unavoidable enum membership change.
The scorer never leaks the trusted answers/roles to the wire. Descriptive
role names, unit and only opaque ID/text pairs are visible. Grading separates
exact integer, supplied unit, membership, exact role map, full contract and
abstention or failed response. Do not infer that the model lacks a fact when
a required passage missed the top-k, or that correct output proves causal
use of supplied evidence. The reviewed arm is an oracle diagnostic, not a
deployment retriever or an isolated intervention on one token.
