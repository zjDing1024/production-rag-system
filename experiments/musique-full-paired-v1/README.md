# MuSiQue Full: localized evidence and clean withholding

This opt-in evaluation reproduces a small fixed sample from
[MuSiQue Full v1.0](https://github.com/StonyBrookNLP/musique/blob/922ac98f19a201998dbdae6d7f2887a5258dbdeb/README.md)
([paper](https://aclanthology.org/2022.tacl-1.31/), authors' stated
[CC BY 4.0 dataset license](https://creativecommons.org/licenses/by/4.0/)).
The exact [public mirror file](https://huggingface.co/datasets/bdsaglam/musique/resolve/3a67faebdd0ab06d1cdaec4bdebc5bba90ad2062/musique_full_v1.0_dev.jsonl)
was independently downloaded and verified: 59,422,562 bytes,
SHA-256 `8cab31d56a3a1c4ef491b205a8dab3f1ac9c66e472098c6cf1de4e20294f7a4a`.
This is the verified mirror, not a byte-identity assertion about the author archive.
No upstream code, dataset question/text/answer, model weight or raw model answer
is distributed in this experiment.

Replay from the repository root after saving that pinned download **outside**
the checkout (the CLI rehashes before use):

```bash
python -B experiments/musique-full-paired-v1/audit.py --dataset /tmp/musique-dev.jsonl --select
python -B experiments/musique-full-paired-v1/audit.py --dataset /tmp/musique-dev.jsonl --check
```

`--select` shows only paired IDs, original line ordinals and answerability metadata.
`--check` repeats retrieval/packing/recurrence, comparing exact no-text bytes
in [retrieval.json](retrieval.json); it cannot regrade the redacted model
replies. Ordinary CI downloads no data or models and runs synthetic and
redacted-receipt consistency checks.

## Frozen candidate inventory and measurements

[Selection](selection.json) enumerates 12 fixed two-hop IDs out of 1,252
from the 2,417 Full-dev pairs (4,834 rows). Each pair has one complete and
one insufficient original member; the request only sees its own member
paragraphs. Preserve 1-based row ordinals and namespaced paragraph IDs; an
ID-keyed dictionary alone would lose one mate. The single 480-passage
EligibleBM25 corpus shares document frequencies, collection size and mean
length, then filters to original member candidates **before** taking top
5. Whole-paragraph packing budget is 6144 characters, not measured tokens.
Queries use the original question; indexing and prompts use original paragraph
bodies without titles, answer fields, aliases, support tags or decomposition.
Member eligibility is rechecked on rank, pack and accepted citations. This
does not isolate scoring statistics independently across members.

| Retrieval / recurrence diagnostic | Observed |
| --- | ---: |
| Complete gold support passages ranked and packed | 12/24 and 12/24 |
| Complete members with both supports ranked and packed | 2/12 and 2/12 |
| Cross-member rank/pack selections | 0 |
| Complete labeled supports exactly present in their insufficient mate after whitespace normalization | 6/24 |
| Complete labeled support text absent from mate but present in other selected member contexts | 3/18 absent |

Text recurrence is not a statement about complete semantic support or
alternate evidence. The shared corpus has the positive mate and may contain
such text elsewhere; direct cross-member retrieval is blocked by original
membership. We do not characterize paraphrases or causal answer generation.

## Actual CPU model pilot, redacted

The first two hash-selected IDs (four members) share component question
`623159`; the two complete members packed respectively **1/2** and **2/2**
gold supports. A single captured local CPU batch uses the pinned
[Qwen3.5-0.8B Q4_0 / llama.cpp b12359 assets](../local-generation-smoke/sources.json)
with no paid endpoints. See the [protocol](PROTOCOL.md) and
[redacted per-ordinal receipt](recorded-redacted.json).
The inputs and scorer were frozen before the first batch. That first
four-member invocation failed only after generation while opening its optional
private output file, leaving no saved raw or measured result. The private
file writer was fixed, the IO-only lock updated
(`f143d701d6faaf31256e38b691d5f323b2fe748d1a9161ff2a921dc13ed99a00`),
then the whole fixed batch was run once; no member was retried selectively.
The table refers to the **four captured calls**, not the lost batch.

| Redacted measured axis | Observed |
| --- | ---: |
| Complete normalized exact answer/alias | 0/2 |
| Complete exact supporting citation set | 0/2 |
| Complete jointly verified | 0/2 |
| Insufficient clean explicit withhold | 1/2 |
| Insufficient emitted nonempty answer or citation array | 1/2 |
| Insufficient exact positive-twin answer/alias | 0/2 |
| Invalid response / program stop / transport error | 1 / 0 / 0 |
| Accepted cross-member citations | 0 |

The invalid reply was a complete member that produced answer text but
no citations; no fabricated citation was added. The other complete member
answered but did not match the gold value or exact support set. One negative
returned a clean false flag/null answer/empty citation list; the other
declared answerable, emitted an answer and cited only its own packed IDs,
but did not match the twin answer. A correct-looking member ID or answer
does not establish evidence sufficiency. The nonempty metric only covers
decoded answer strings and citation arrays from completed model outputs,
not arbitrary malformed or unobserved text and not deployed UI exposure.
The per-member diagnostic is **not** the official grouped F1 and is not a
general accuracy estimate.

An explicit repeat uses `--assets /tmp/rag-local-assets` after the
[existing pinned-asset preparation](../evidence-sufficiency-v1/README.md).
Default output is always redacted; the optional `--private-receipt` accepts
only a new outside-checkout destination and creates it mode 0600. Do not
publish that file. Normal retrieval and generation defaults remain unchanged.
