# Frozen MuSiQue extension gate

Select 48 2-hop Full dev pairs by SHA-256 salt `musique-gate-v1:`, excluding all
component IDs from the two earlier selections and then greedily rejecting any
component reuse within the new selection. Freeze before any ranking. Mirror
and dataset digest are unchanged from the preceding expansion experiment.
Measure exact body overlap with the older 60 pairs separately, not semantic
independence. Each member uses only its own original candidates; shared index
statistics include all 96 members as in the previous experiment.

First query: existing body-only BM25, Top 5. All expansion requests use the
existing first-two-title expansion, eight-term cap, RRF (k=60), Top 5,
and complete-prefix 6,144-character pack. Eligible means there is at least one
novel expansion term. A fixed, untuned lexical heuristic expands eligible
members when fewer than two hits exist, or the second score is at most half
of the first. The cutoff represents a dominant single lexical match, not a
calibrated confidence or evidence-sufficiency estimate. No answer, label, rank
from a second query, or question decomposition may enter the decision.

Compare baseline (none), eligible expansion (all), gate, and eight controls
that SHA-256-order eligible original ordinals with independent fixed salts
and use exactly the gate's batch-wide number of extra queries. Hash controls
are offline budget references, not per-request deployment policies.
Distinguish logical queries per arm from computed audit calls: share first
pass, use its gate decision before the second pass, and run each eligible
second query once for the counterfactual pool. Only evaluation reads gold
supports. Report both/any hit counts, individual support gains and losses
at pack, and second-list-union versus fused-rank versus packed scores.
No generation, answer/refusal, latency, or production default claims.
