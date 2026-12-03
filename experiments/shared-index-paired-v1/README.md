# Shared-index retrieval and paired evidence diagnosis

From the repository root, no model or downloads required:

```bash
python -B experiments/shared-index-paired-v1/audit.py --case python-accumulate-isqrt
python -B experiments/shared-index-paired-v1/audit.py --case sqlite-left-count
python -B experiments/shared-index-paired-v1/audit.py --check
```

Two ordinary questions run through **one shared BM25 index**, not through
separately prefiltered premise scopes. The index has 479 chunks: eight
original reviewed summaries (including four nearby distractors) and 471
chunks rebuilt from the existing six Flask documents at 36 words and
nine-word overlap. Project corpus bytes are checksum verified. This is
a curated, Flask-heavy pilot, not a general retrieval benchmark.

## Pinned sources and expected results

| Question | Exact reviewed premises | Expected |
| --- | --- | ---: |
| Python `sum(map(math.isqrt, itertools.accumulate([2, 3, 4], initial=1)))` | [CPython 3.13.0 accumulate incl. initial](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/Doc/library/itertools.rst#L101-L111), [isqrt](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/Doc/library/math.rst#L206-L210) | 7 |
| SQLite LEFT JOIN and `count(*) - count(r.v)` on the fixed inputs | [LEFT JOIN](https://www.sqlite.org/lang_select.html#fromclause), [count(*) versus count(X)](https://www.sqlite.org/lang_aggfunc.html#count) | 2 |

Python: the initial term and successive totals are 1, 3, 6, 10. Their
integer square roots are 1, 1, 2, 3. SQLite: joined values are 7, NULL, 0
and a NULL added for the unmatched left row. All four rows count for
`count(*)`, both 7 and 0 count for `count(r.v)`; subtract 2 from 4.
The RAG runner does not execute arbitrary Python expressions or SQL. Independent runtime
checks are separate.

The SQLite HTML links are for convenient navigation; the 3.46.1 [release
archive](https://www.sqlite.org/2024/sqlite-doc-3460100.zip) with exact
archive/member hashes pins the reviewed evidence. See
[source manifest](source-manifest.json), the [CPython PSF Version 2 notice](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/LICENSE)
and [SQLite public-domain notice](https://www.sqlite.org/copyright.html). The
new index text is original concise paraphrase, not redistributed upstream
documents. The already existing background includes [Flask's BSD-3-Clause
notice](../../NOTICE.md).

## Separating retrieval from downstream failure

The [frozen protocol](PROTOCOL.md) traces each required ID's index membership,
full lexical rank, top-three membership and final packed status. The
reviewed arm replaces only necessary lowest-ranked nonrequired entries and
never silently pads a packet. Each packet uses three slots, a 900-character
cap and a maximum 180-character paired difference. Synthetic tests
distinguish not indexed, ranked-out, packing loss, and unequal-budget
rejection. They are not measured misses on these two questions.

| Fixed question | Natural required ranks | Natural / reviewed context size | Observed intervention |
| --- | --- | --- | --- |
| Python | initial rule 3, isqrt 1 | 3 / 3 slots, 522 / 522 excerpt chars | None |
| SQLite | LEFT JOIN 2, COUNT 1 | 3 / 3 slots, 422 / 422 excerpt chars | None |

For both questions the required passages already enter the natural context.
The [plans](plan.json) show no replacements. Requests are byte-equivalent
when serialized by the client within each pair, including passage order,
IDs, symmetric candidate enums, instructions, model settings and seed.
They are identical-input repeats, **not** a measured evidence-packet
treatment. Under an incomplete packet the model might still know an answer;
correct numbers alone would not verify citation support.

Exactly four real CPU calls (two questions, one request in each named arm).
Both calls per question returned the same content:

| Model output | Correct integer | Exact roles | Fully verifies |
| --- | --- | --- | --- |
| Python **2** | No; expected 7 | Yes | No |
| SQLite **1** | No; expected 2 | No; swaps COUNT and LEFT JOIN citations | No |

Each arm has **0/2** exact integers, **1/2** exact two-role maps,
**2/2** distinct packed citation IDs and exact output units, and **0/2**
fully verified; no abstentions, response-validation errors or transport
errors. SQLite's INNER join distractor was not cited, though 1 happens
to match the separate INNER case. That coincidence does not establish the
model's reasoning. The two failures occurred even while both reviewed
sources were already packed; they do not show a retrieval miss, general
model accuracy, or a causal estimate of evidence use.

The lock SHA-256 fixed before execution was
`9036acd8a5f039f98ecf21ece4dc0439854d5fdbf2e397b71ae7ec0a42d9c8c3`.
[Raw local requests/results](recorded-live.json) and offline replay use
[Qwen3.5-0.8B Q4_0 and llama.cpp b12359](../local-generation-smoke/sources.json).
An opt-in repeat uses `audit.py --assets /tmp/rag-local-assets` after
the [pinned public asset preparation](../evidence-sufficiency-v1/README.md).
No paid resources or deployment, and no default path changed.
