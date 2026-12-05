# Does one title-driven second search recover missing support?

This is a model-free, opt-in retrieval experiment on 48 MuSiQue Full two-hop dev pairs. Ordinary BM25 is compared with that same first search plus at most one title-expanded query and reciprocal-rank fusion. Both arms use the same shared body-only index, original member whitelist, five final hits and 6,144-character prefix cap. No default product path changed.

## Measured outcome

| Positive-member metric | BM25 | Expansion + fusion |
| --- | ---: | ---: |
| Labeled support passages at rank and pack | 50/96 | 49/96 |
| Both required passages at rank and pack | 12/48 | 13/48 |
| At least one required passage at rank and pack | 38/48 | 36/48 |

The full-evidence count rose by one while overall passage coverage fell by one: 45 positives kept their number of supports, one went from 1→2, and two went from 1→0. One support ID was added and two were lost, with no same-count swaps. Row 1385 gained p18; rows 2412 and 4235 lost p12 and p7 respectively. Both arms packed all five ranked passages on every observed member, so this run measures ranking changes, not a packing-budget intervention. The synthetic tests exercise prefix stopping when a real cap binds.

There were 96 first searches and 94 second searches (two skips), or 96 versus 190 BM25 calls as standalone arms. Of the 48 insufficient-context members, 30 changed ordered rank and pack. Thirty-three had one labeled support, 15 had none; the expansion arm lost the sole labeled support on three and left the other 45 support counts unchanged. This is not a refusal or semantic-sufficiency metric. Zero model requests and zero cross-member rank, title-seed or pack events were observed.

One shared index contains 1,920 passages and shares collection statistics across all 96 members, even though candidates are strictly member-local. From 1,252 two-hop groups, excluding every previous component ID left 1,212 eligible groups. The 48 chosen groups have 91 distinct component IDs in 96 slots; five IDs recur across nine affected pairs. Zero new positive-support bodies exactly match any old selected candidate after whitespace collapse. Of the 96 new positive-support occurrences, 33 appear verbatim under this normalization in their own insufficient-context mate, while 63 do not; 11 of those 63 reappear in a different new selected member. This only measures exact body recurrence. The selection is disjoint by component ID relative to the prior portfolio pilot, not a guarantee of content disjointness or independent questions.

The expansion heuristic changes query composition, introduces an extra search and then fuses ranks. This small paired dev study does not isolate those effects, measure QA quality or latency, or show a general advantage. In particular, a small gain in complete evidence did not justify promoting this to a default.

## Reproduce

With Python 3.11 or 3.12, from the repository root, point the CLI at your own copy of the [exact Full dev JSONL](https://huggingface.co/datasets/bdsaglam/musique/resolve/3a67faebdd0ab06d1cdaec4bdebc5bba90ad2062/musique_full_v1.0_dev.jsonl). Store it outside the repository. The program verifies its byte length and SHA-256 before reading any rows; it does not fetch data or run a model.

```bash
python -B experiments/musique-expansion-v1/audit.py --dataset /tmp/musique-full-dev.jsonl --check
python -B -m unittest discover -s experiments/musique-expansion-v1 -p 'test_*.py' -v
```

Use `--select` to emit ID/ordinal selection, or `--plan` to regenerate the full redacted receipt. CI runs the dataset-free tests only. The shipped receipt contains rank/pack IDs, labels, aggregate counts and hashes, not question text, titles, terms, passages or answers. Its SHA-256 is `2c6cc6b8d50ec682ecd553f4e29350369064612a9ce2184dfca5338d17a0e769`. [Protocol](PROTOCOL.md), [selection](selection.json) and [hash lock](protocol.lock.json) were fixed before the first ranking. An initial lock incorrectly assumed that all insufficient-context members had no flagged support; the validator was corrected and re-locked before any rankings were produced, without changing the selection or ranking recipe.

[MuSiQue](https://aclanthology.org/2022.tacl-1.31/) data is [CC BY 4.0 as declared by the authors](https://github.com/StonyBrookNLP/musique/blob/922ac98f19a201998dbdae6d7f2887a5258dbdeb/README.md). [IRCoT](https://aclanthology.org/2023.acl-long.557/) is the method reference for using earlier retrieval to inform later retrieval; its [reference source is Apache-2.0](https://github.com/StonyBrookNLP/ircot/blob/3c1820f698eea5eeddb4fba3c56b64c961e063e4/LICENSE). Neither its code nor any third-party passages are vendored here. This study uses titles and one extra lexical query instead of alternating language-model reasoning and retrieval.
