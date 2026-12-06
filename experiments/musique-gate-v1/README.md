# Is a second MuSiQue query worth the budget?

This is an opt-in offline evaluation; no service defaults change. The idea
of triggering retrieval only when needed comes from Jiang et al.'s
[FLARE](https://aclanthology.org/2023.emnlp-main.495/),
[author implementation and MIT license](https://github.com/jzbjyb/FLARE/blob/ec4b06b502b5ab54f3f9236b0112a5d28482e7bb/LICENSE).
FLARE uses low model token confidence in predicted text to retrieve; this
original comparison instead uses a fixed first-pass lexical score ratio, no
model, and the earlier title-expansion mechanism. It is not a reproduction.

Download the pinned [MuSiQue-Full dev mirror](https://huggingface.co/datasets/bdsaglam/musique/resolve/3a67faebdd0ab06d1cdaec4bdebc5bba90ad2062/musique_full_v1.0_dev.jsonl)
separately (59,422,562 bytes; SHA-256 `8cab31d56a3a1c4ef491b205a8dab3f1ac9c66e472098c6cf1de4e20294f7a4a`).
[Authors' release](https://github.com/StonyBrookNLP/musique) reports CC BY 4.0
for data; the mirror was not byte-compared to the original Drive copy.
No question, paragraph, expansion text, or answers are committed.

```sh
python -B experiments/musique-gate-v1/audit_gate.py --dataset /path/to/musique_full_v1.0_dev.jsonl --check
python -B -m unittest discover -s experiments/musique-gate-v1
```

| Policy | Extra queries / 96 members | All supports / 48 positives | Any support / 48 | Support passages / 96 |
| --- | ---: | ---: | ---: | ---: |
| First query only | 0 | 13 | 41 | 54 |
| Expand if terms exist | 94 | 14 | 42 | 56 |
| Lexical gate | 9 | 13 | 41 | 54 |
| Eight separate matched-budget hash controls | 9 each | 13 each | 41 each | 54 each |

At the same budget, the gate did not beat any of the frozen controls and
did not recover the one extra complete case. Full expansion added three
packed supports and displaced one; raw list union held 58 supports, fused
rank and pack both held 56. Gate and baseline had the same annotated
coverage, not the same ordered context: 3/48 negatives changed pack after
gating. The shared audit physically ran 190 BM25 queries to obtain the
counterfactuals; 105 is the gate policy's logical standalone count.
These are not latency, answer, or abstention measurements.

The sample contains 96 distinct component IDs, none used by the preceding
60 pairs; 0/96 new annotated positive support bodies matched an earlier
candidate body after whitespace folding. This is not semantic independence
or inference about the whole benchmark. The single lexical heuristic was
not retuned. Keep the single-query default and move to an end-to-end
retrieval/generation/citation decision trace, not more thresholds.
See [pre-run protocol](PROTOCOL.md) and [per-member receipt](receipt.json).
