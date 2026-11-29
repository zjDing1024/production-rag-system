# One-source typed durations: align wire schema and application acceptance

From the repository root, no model or network needed:

```bash
python -B experiments/go-one-citation-v1/one_source.py --case fallback
python -B experiments/go-one-citation-v1/one_source.py --case fallback-removed
python -B experiments/go-one-citation-v1/one_source.py --check
```

The first command packs a single reviewed Go excerpt. The second asks
the same question but has its exact source absent, and stops before
ranking as `no_matching_scope`. The third runs both frozen paths and
audits the recorded local CPU wires; it does not re-run the model.

The reusable opt-in entry is:

```bash
PYTHONPATH=src python -B -m rag_foundation.one_source_answer \
  --chunks CHUNKS.jsonl --catalog CATALOG.json --request REQUEST.json
```

Use [the indexed pipeline](../../docs/indexed-scope-pipeline.md) formats for
operator-reviewed documents, complete claims, and the query/scope request.
The output is an offline plan unless an explicit
`--endpoint http://127.0.0.1:PORT` with an already running compatible local
server is supplied. Only a fingerprint-bound, exact-scope reviewed integer
duration in s or ms and one packed chunk enable dispatch. The module never
discovers a server or downloads a model. A product result marked
`contract_valid` validates shape, not factual support: even a correctly
formatted but wrong duration with the packed citation can pass. It therefore
returns `semantic_support: unverified`. Only this experiment's independent
oracle evaluates value, unit, ID and locator against reviewed expected facts.

## Three fresh reviewed source facts

| Go 1.24.0 scoped source fact | Expected |
| --- | --- |
| [`net.Dialer` effective fallback delay when configured zero](https://github.com/golang/go/blob/3901409b5d0fb7c85a3e6730a59943cc93b2835c/src/net/dial.go#L291-L297) | 300 ms |
| [Initialized package `DefaultTransport.TLSHandshakeTimeout`](https://github.com/golang/go/blob/3901409b5d0fb7c85a3e6730a59943cc93b2835c/src/net/http/transport.go#L45-L56) | 10 s |
| [`dnsReadConfig` initial timeout before file overrides](https://github.com/golang/go/blob/3901409b5d0fb7c85a3e6730a59943cc93b2835c/src/net/dnsconfig_unix.go#L19-L24) | 5 s |

Zero is a configuration sentinel in the first question, not its effective
duration. The second is not the zero-valued field of an arbitrary
`Transport`. The third is not an observed DNS deadline. We use original
MIT-licensed summaries rather than redistributing Go source. Official
[Go BSD-3-Clause license](https://github.com/golang/go/blob/3901409b5d0fb7c85a3e6730a59943cc93b2835c/LICENSE)
and exact pinned source file hashes are in the [manifest](source-manifest.json).

## Pair design and actual outcome

The [protocol](PROTOCOL.md), [fixtures](oracle.json), validator tests and
[lock](live.lock.json) were fixed before the six CPU calls (lock SHA-256
`c19ebbfc054bd97aa4d60af25a77936e22f780cddcfd4bad58930ae931e57be2`).
The two arms use the same Qwen3.5-0.8B Q4_0 (Apache-2.0 base) and llama.cpp
b12359 (MIT) [pinned assets](../local-generation-smoke/sources.json).
The original question, packed source, prompt, integer/unit fields, settings,
and application validator stay identical. Exactly one key in the answer
branch changes: citation list `maxItems` 3→1. Both require at least one item
when answering and no items with null duration fields when abstaining.
The application always enforces exactly one packed ID.

| Recorded outcome | Legacy max 3 | Strict max 1 |
| --- | ---: | ---: |
| Actual CPU requests | 3 | 3 |
| Exact number, unit, citation ID and upstream locator | 3/3 | 3/3 |
| Citation cardinality rejections | 0 | 0 |
| Missing-evidence stops before ranking (no request) | 2/2 | 2/2 |
| Transport / response-invalid / model abstention | 0 / 0 / 0 | 0 / 0 / 0 |

There is **no observed accuracy improvement**. The previous libcurl duplicate
failure did not recur in either arm on these three Go cases, given this fixed
prompt. The narrower wire contract only aligns enforced cardinality with the
application; synthetic receipts cover duplicate, empty and unknown IDs. Raw
typed fields are scored independently, but no rejected answer is repaired or
accepted. One allowed ID and locally resolved URL measure citation wiring,
not multi-source or autonomous source selection. This experiment did not run
Go program/network behavior, an unseen holdout, or latency benchmarks.

[Original wire requests and results](recorded-live.json) · [Offline plans](plan.json).
Earlier [libcurl results](../libcurl-typed-units-v1/README.md) and bytes stay unchanged.

Explicit optional local repeat on Linux x86_64 (public assets ~586 MB):

```bash
python -B experiments/evidence-sufficiency-v1/prepare_assets.py --directory /tmp/rag-local-assets
mkdir -p build
python -B experiments/go-one-citation-v1/one_source.py --assets /tmp/rag-local-assets > build/go-one-citation.json
```

Normal tests and CI reproduce frozen bytes without downloads or model execution.
