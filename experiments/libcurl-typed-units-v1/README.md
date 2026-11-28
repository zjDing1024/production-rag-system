# libcurl documented defaults: one typed value, unit, and provenance

Run from the repository root with standard-library Python:

```bash
python -B experiments/libcurl-typed-units-v1/live.py --plan
python -B experiments/libcurl-typed-units-v1/live.py --check
```

These run real indexed scoped BM25 on the frozen excerpts, reproduce the
request pairing and audit the observed model responses offline. They do not
execute the model, access a libcurl endpoint, or download anything.

## Pinned evidence

| libcurl 8.12.1 option | Documented effective default, native unit |
| --- | --- |
| [`CURLOPT_CONNECTTIMEOUT`](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/docs/libcurl/opts/CURLOPT_CONNECTTIMEOUT.md#L30-L61) | 300 s |
| [`CURLOPT_CONNECTTIMEOUT_MS`](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/docs/libcurl/opts/CURLOPT_CONNECTTIMEOUT_MS.md#L31-L62) | 300000 ms |
| [`CURLOPT_TIMEOUT`](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/docs/libcurl/opts/CURLOPT_TIMEOUT.md#L31-L63) | 0 s |
| [`CURLOPT_TIMEOUT_MS`](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/docs/libcurl/opts/CURLOPT_TIMEOUT_MS.md#L31-L38) | 0 ms |
| [`CURLOPT_ACCEPTTIMEOUT_MS`](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/docs/libcurl/opts/CURLOPT_ACCEPTTIMEOUT_MS.md#L30-L35) | 60000 ms |

Zero is a real documented value, not null or lack of evidence. No conversion
receives credit. The five records are original MIT-licensed brief summaries;
upstream source/license and exact source file hashes are in
[the manifest](source-manifest.json). See [curl's license](https://github.com/curl/curl/blob/57495c64871d18905a0941db9196ef90bafe9a29/COPYING).
No upstream implementation or test code is copied.

Two negative cases retain the same question, exact typed scope and four
remaining records (including the seconds counterpart), while removing only
the direct millisecond-option evidence. The scope gate stops before ranking
in both arms, regardless of cross-references or possible unit conversion:
absence of direct evidence is not a claim that the option has no default.
In a separate unscoped BM25 diagnostic, both negative queries rank the
retained FTP accept-timeout summary first, not the seconds sibling. That
probe did not give context to a model.

## Ten actual CPU calls

Pinned [asset/permission references](../local-generation-smoke/sources.json):
Qwen3.5-0.8B Q4_0 (base model Apache-2.0), llama.cpp b12359 (MIT), loopback-only.
[Schema documentation](https://github.com/ggml-org/llama.cpp/blob/b1b770d90d94cad9e9ea5b993bdbc383a522fb28/grammars/README.md)
describes token-format constraints, not semantic truth or unique citation
validation. [Protocol](PROTOCOL.md), five pairs, and [lock](live.lock.json)
were fixed before execution (lock SHA-256
`c85526489b799ffb8da6f144b65a0a1aaf0e3b51db1a0d1c485f83c794f23557`).
The baseline asks for a string (exact integer and unit after trim); the typed
arm requires a JSON integer and `s` or `ms`. Both see the same unit labels,
original question, excerpt, top-1 citation enum, temperature, seed and budget;
answer formatting instructions and response schema change together.

| Checked outcome | Free-form | Typed fields |
| --- | ---: | ---: |
| Actual CPU requests | 5 | 5 |
| Exact accepted value, unit, one citation ID and source URL | 0/5 | 3/5 |
| Bare correct number with unit omitted | 5/5 | 0/5 |
| Invalid under experiment protocol (duplicate citation) | 0/5 | 2/5 |
| Deterministic pre-rank no-call controls | 2/2 | 2/2 |
| Model abstentions / transport errors | 0 / 0 | 0 / 0 |

Each baseline response had the correct bare number and expected citation ID
but omitted its unit. Three typed responses passed all four checks. The
other two (`CONNECTTIMEOUT_MS`, `ACCEPTTIMEOUT_MS`) had the correct raw
value/unit fields but repeated the same citation ID, so neither was
accepted, deduplicated, retried, or counted as an exact success. The
inherited answer schema allows 1–3 citation list items; the application
requires exactly one packed ID. These are schema-allowed outputs rejected
by the stricter application contract, not violations of the llama.cpp schema. Those five
raw typed field pairs are a diagnostic, not 5/5 correct outputs. Only one
chunk ID was permitted per top-1 context, and the URL is locally resolved;
this tests exact citation wiring and application validation, not independent
model citation selection or semantic entailment. The `_MS` name suffix alone
predicts all five unit labels; unit correctness by itself does not establish
evidence use. These are five related options across just three fact families,
not independent samples or a causal claim about schema alone.

[Raw requests and responses](recorded-live.json) ·
[Offline plan](plan.json) · [Fixture](oracle.json).
No latency estimates, libcurl runtime test, free-text scope inference,
production claim, or new default behavior.

Explicit optional CPU repeat on Linux x86_64 (public assets ~586 MB):

```bash
python -B experiments/evidence-sufficiency-v1/prepare_assets.py --directory /tmp/rag-local-assets
mkdir -p build
python -B experiments/libcurl-typed-units-v1/live.py --assets /tmp/rag-local-assets > build/libcurl-typed-units-live.json
```
