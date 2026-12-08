# From ranked passages to CPU answers and checked citations

This opt-in diagnostic reuses yesterday's single-query BM25 trace and the
existing bounded JSON generation contract, with no changes to serving.
It samples three paired MuSiQue-Full questions, one per positive packet
containing zero, one or two annotated supports. For the two-support
positive it additionally drops one support or one distractor, one at a
time without reranking or refill. See the [frozen protocol](PROTOCOL.md).

[MuSiQue](https://aclanthology.org/2022.tacl-1.31/) and the
[authors' data](https://github.com/StonyBrookNLP/musique) (CC BY 4.0)
define the paired question/candidate construction. A fixed
[development mirror](https://huggingface.co/datasets/bdsaglam/musique/resolve/3a67faebdd0ab06d1cdaec4bdebc5bba90ad2062/musique_full_v1.0_dev.jsonl)
is checked by SHA-256; it was not byte-compared to the authors' Drive.
The [pinned CPU asset manifest](../local-generation-smoke/sources.json)
identifies the community Q4_0 quantization of Qwen3.5-0.8B
([base license](https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/2fc06364715b967f1860aea9cf38778875588b17/LICENSE),
Apache-2.0) and [llama.cpp b12359](https://github.com/ggml-org/llama.cpp/releases/tag/b12359)
([MIT license](https://github.com/ggml-org/llama.cpp/blob/b1b770d90d94cad9e9ea5b993bdbc383a522fb28/LICENSE)).
The two controls and evaluation harness are original and not an official
model benchmark.

```sh
python -B -m unittest discover -s experiments/musique-e2e-v1
python -B experiments/musique-e2e-v1/run.py --dataset /path/to/full-dev.jsonl --check
# Optional real CPU run after preparing the pinned assets as described in
# ../local-generation-smoke/README.md; write a fresh output, not the receipt.
python -B experiments/musique-e2e-v1/run.py --dataset /path/to/full-dev.jsonl --assets /path/to/assets > /tmp/new-e2e.json
```

`--check` recomputes the actual first-query packs and all eight request
hashes from the public benchmark and checks the redacted receipt; it does
not regenerate answers or reconstruct raw response hashes. The archived
[plan](plan.json) and [receipt](recorded.json) contain no raw passages,
answers, arbitrary server strings, local paths, or model weights.

## Download-free walkthrough

From the repository root, with Python 3.11+ and no package installation:

```sh
python -I -S -B experiments/musique-e2e-v1/receipt_replay.py --case 2922
python -I -S -B experiments/musique-e2e-v1/receipt_replay.py --json
```

Start with 2922: the original, removed-support and removed-distractor
variants share the same ranked IDs but pack 2/2, 1/2 and 2/2 annotations.
The first and last visibly answered without citations and missed the
frozen alias match; in the middle case the answer fields are unobserved,
not known empty, and the alias is not graded. All three were rejected.
Then compare 964 (benchmark positive, 1/2 packed, clean withhold),
821 (benchmark insufficient, clean withhold) and 391 (benchmark
insufficient, visibly uncited and rejected). On the two insufficient
members, 1/1 counts the annotations remaining for that member, not
sufficient evidence. Alias diagnostics are not semantic judgments.

The CLI hashes the bundled receipt before reading it. No retrieval,
prompt reconstruction, server request or rescoring occurs. The
dataset-based `run.py --check` above is a separate verification level.
The original receipts and all serving defaults remain unchanged.

## Actual results

All eight requests returned HTTP 200. This is not answer acceptance:
two responses cleanly withheld and six were invalid under the frozen
contract. Four had a nonempty answer but no citations, including both
complete-evidence packets. The other two failed the completion/parser
check before available answer fields could be graded; this receipt does
not distinguish their finish and parse causes.

| Positive member | Variant | Annotated supports packed | Result |
| --- | --- | ---: | --- |
| 3541 | original | 0 | invalid before grading |
| 964 | original | 1 | clean withhold |
| 2922 | original | 2 | nonempty answer, no citation (rejected) |
| 2922 | drop first support | 1 | invalid before grading |
| 2922 | drop first distractor | 2 | nonempty answer, no citation (rejected) |

For the three original insufficient-context members, one withheld and
two generated nonempty but invalid uncited answers. None were surfaced
by the contract as accepted answers; this does not turn invalid outputs
into model refusal. For the two complete-evidence calls on the same
positive, neither matched an answer alias or the annotated citation set.
No cross-member or unlisted citation was accepted. No change to production
defaults. Five new offline tests and the pinned-dataset replay verify the
request and receipt. No claims about latency, generally improved refusal,
or population-level accuracy.
