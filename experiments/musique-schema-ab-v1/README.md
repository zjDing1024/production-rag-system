# MuSiQue: matched decoding-contract A/B (2026-12-10 MYT)

An opt-in diagnostic. The original generator and serving defaults are unchanged.
[MuSiQue](https://github.com/StonyBrookNLP/musique) Full dev (CC BY 4.0; pinned
download in the [paired panel](../musique-full-paired-v1/README.md)) provides
answerable/insufficient twins. We studied the pinned llama.cpp
[grammar documentation](https://github.com/ggml-org/llama.cpp/blob/b1b770d90d94cad9e9ea5b993bdbc383a522fb28/grammars/README.md)
and [JSON Schema converter](https://github.com/ggml-org/llama.cpp/blob/b1b770d90d94cad9e9ea5b993bdbc383a522fb28/common/json-schema-to-grammar.cpp)
([MIT](https://github.com/ggml-org/llama.cpp/blob/b1b770d90d94cad9e9ea5b993bdbc383a522fb28/LICENSE)).
The model is Qwen3.5-0.8B Q4_0 (base Apache-2.0); the exact downloads and
checksums are in [sources.json](../local-generation-smoke/sources.json).

The [protocol](PROTOCOL.md) froze three new pair IDs with 0/1/2 positive
packed supports. Nothing except JSON Schema changed between paired requests.
The stricter arm uses answerable:true with one to five allowed citations,
or answerable:false with null and no citations. Application validation still
checks nonblank answer, distinct IDs, and support independently.

| On the same six packets per arm | Legacy | Branched |
|---|---:|---:|
| HTTP 200 / finish stop / parsed object (each) | 6 | 6 |
| Meets branched wire shape | 4 | 6 |
| Application accepted answer | 3 | 5 |
| Explicit withholding | 1 | 1 |
| Invalid response | 2 | 0 |
| Insufficient twins with visible answer/citations | 3/3 | 3/3 |
| Insufficient twins cleanly withheld | 0/3 | 0/3 |
| Positive alias and exact two-support citation set | 0/3 | 0/3 |

There were 12 actual CPU calls (b12359, no retries). On positive 3183
(zero supports) and insufficient 1518, the legacy arm had uncited text;
the branched arm produced format-valid answers citing packed distractors.
The single withholding in each arm was positive 1545 with one support.
Positive 1445 had both supports packed but neither arm matched the alias or
the exact support set. Parsing and app acceptance improved in this panel;
grounded correctness did not. This is not a reason to promote the grammar
as a safety or accuracy gate. Of the sampled labels, not all answers were
necessarily logically impossible; these are annotated-sufficiency diagnostics.
The cases are purposive, pair-disjoint from the last panel by ID only, and
arm order is tied to member label, not randomized within label. No timing,
independent-content, or general performance claim.

## Reproduce (Linux, Python 3.11/3.12 or later)

Offline schema/receipt tests without data, weights, or packages:
```sh
python -B -m unittest discover -s experiments/musique-schema-ab-v1 -v
```

Reconstruct both inputs from the pinned dataset and verify stored metadata:
```sh
python -B experiments/musique-schema-ab-v1/run.py --dataset /path/to/dev.jsonl --check
```

With pinned assets laid out as described in [sources.json](../local-generation-smoke/sources.json),
`--assets /path/to/asset-directory` in place of `--check` performs the 12 CPU calls
with a locally bound server and prints a separate redacted capture. The code
checks the exact server and model; weights, text and raw responses are not
included. CI verifies the recorded result offline and does not rerun inference.
