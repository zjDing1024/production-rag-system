# MuSiQue Full paired diagnostic, predeclared

Use bytes pinned to Full v1.0 dev JSONL from the verified public mirror.
Freeze 12 two-hop pair IDs before ranking, by ascending SHA-256 of
`portfolio-musique-full-2hop-v1:` plus the original paired ID, with ID
as tie breaker. Keep original one-based row ordinals and both original
contexts; not public benchmark train/test or an official benchmark score.
No third-party text, raw text replies, or weights are included here.

Index the 24 selected members once with the repository's EligibleBM25
wrapper. IDs are namespaced by original row ordinal and paragraph index.
Filter to original member candidates before top-k=5 and recheck at packing
and citation admission; rank statistics (DF, collection size, mean length)
are shared even though exposures are member-local. Same 6144-character
whole-paragraph cap for both mates; no title, support marker, labels,
decomposition or answer aliases are supplied. Report exact-whitespace-
normalized support recurrence as a diagnostic, not semantic evidence
reappearance or model guessing. No role ranking from support list order.

Pilot only the first two selected IDs: four original-ordinal members, one
opportunity per member, no retry. Use the exact frozen retrieval packs and
public pinned Qwen3.5-0.8B Q4_0 / llama.cpp local CPU with seed 42, temperature
0, max 320 generated tokens. Text reply must explicitly declare sufficiency.
The schema allows a false flag with payload, to measure response coherence
rather than force withholding inside the grammar. Application metrics
separate clean explicit null + empty citations, any nonempty visible
payload on a negative, official-answer/alias normalized exact (diagnostic
even on negatives), exact positive labeled support set, verified positives,
transport/format failure, and program stops before calls. No inference
context sees labels or other-member text. Never use a positive gold label
to decide whether to call. Missing/invalid transport is not clean withholding.
Results on four members are not official answer or support F1, nor independent
multihop generalization; selected groups may share constituent questions.
