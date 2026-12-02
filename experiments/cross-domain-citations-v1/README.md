# Three-domain typed joint citation pilot

From the repository root, no model, service, or downloads:

```bash
python -B experiments/cross-domain-citations-v1/audit.py --case json-add
python -B experiments/cross-domain-citations-v1/audit.py --case http-weak-get
python -B experiments/cross-domain-citations-v1/audit.py --case css-content-width
python -B experiments/cross-domain-citations-v1/audit.py --check
```

The optional module validates a properly typed integer, a question-specific
range and exact unit, two distinct packed citation IDs, and the exact
assignment of those IDs to two independently reviewed roles. It reports
wrong-value/role outputs as **unverified**, explicitly keeping sound formatting
and assessed truth separate. It does not replace the frozen Bash scorer or
change the documented defaults.

## Frozen sources and independent premises

| Question | Premise 1 | Premise 2 | Expected |
| --- | --- | --- | ---: |
| JSON Patch add at `/a~01b/0`; final index 1 of literal `a~1b` | [RFC 6901 §4](https://www.rfc-editor.org/rfc/rfc6901.html#section-4): decode to the literal `a~1b`, not `a/b` | [RFC 6902 §4.1](https://www.rfc-editor.org/rfc/rfc6902.html#section-4.1): insertion shifts the original elements right | 4 |
| Otherwise-successful origin GET with `If-None-Match: "v7"` and `ETag: W/"v7"` | [RFC 9110 §8.8.3.2](https://www.rfc-editor.org/rfc/rfc9110.html#section-8.8.3.2-2.4): both opaque tags match in weak comparison | [§13.1.2 comparison selection](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.2-2), [listed match](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.2-10.2), [false GET outcome](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.1.2-11): false condition returns 304 | 304 |
| 18px root, 12px element, 10rem border-box width, 1rem horizontal padding each side | [CSS Values 3 dated CRD](https://www.w3.org/TR/2024/CRD-css-values-3-20240322/#rem): use root metrics | [CSS Sizing 3 dated WD](https://www.w3.org/TR/2026/WD-css-sizing-3-20260904/#valdef-box-sizing-border-box): subtract padding and border from border-box width | 144px |

Actual distractors respectively describe replacing an array element, strong
ETag comparison, or an element-relative em. The HTTP comparator definition
does not define which method returns which status, and the response premise
does not define which opaque strings are weakly equivalent.

[Source manifest](source-manifest.json) records the editions and observed
official HTML SHA-256s. The RFCs point to their IETF Trust notices: RFC 6901
and RFC 6902 name Simplified BSD for extracted code; RFC 9110 names Revised
BSD. In the two older RFCs, the notice is on the first page rather than at
a separately linkable #copyright heading. Both dated W3C documents are drafts. **Notice correction:** their pages
link to the [W3C Software and Document License (2023)](https://www.w3.org/copyright/software-license-2023/);
the frozen manifest's older W3C URL is a generic historical document-license
reference, not the actual linked notice. The locked bytes and scores have
not been rewritten. Fixtures are wholly original brief summaries, not
redistributed excerpts or upstream code.

## Deterministic assertions and measured CPU result

The [protocol](PROTOCOL.md), case evidence, model input shape and scorer were
frozen before three real local CPU calls (lock SHA
`4d2cce949d1df6421a081390cc83f3cc5a3da4744947838e55c0619082390d25`).
Real scoped BM25 plus typed attribution admits all three complete
[offline plans](plan.json). Six independent one-record deletions stop before
ranking, and three same-pack swaps with a correct supplied integer stop after
ranking because their citations support the wrong roles. These nine stops
are not model abstentions; none dispatches.

| Domain | Actual returned integer | Exact integer | Unit/packing checks | Exact roles | Fully verified |
| --- | ---: | --- | --- | --- | --- |
| JSON | 17 | No (expected 4) | Pass | Yes | No |
| HTTP | 304 | Yes | Pass | No (assigned strong comparison to the response role) | No |
| CSS | 10px | No (expected 144px) | Pass | Yes | No |

**0/3 fully verified**, despite 1/3 correct integer, 2/3 exact role maps,
3/3 allowed distinct citations, and 3/3 constrained units. All three
responses parsed; no refusal, invalid reply or transport failure. There was
one call per complete case and no retry. The unit is stated in the question
and schema, so that check is not evidence of freely inferred units. All
three candidate IDs are in symmetric enums for each role, and the model sees
only opaque ID/text pairs, not planner labels, source URL, reviewed IDs, or
scores. The three inputs are manually authored, not a large evaluation or
performance benchmark. No browser rendering, HTTP implementation, or JSON
Patch engine is invoked in this RAG run.

The [recorded receipt](recorded-live.json) contains all raw requests, replies
and scores. Exact replay works without assets. For an explicit local CPU
repeat, Linux x86_64:

```bash
python -B experiments/evidence-sufficiency-v1/prepare_assets.py --directory /tmp/rag-local-assets
mkdir -p build
python -B experiments/cross-domain-citations-v1/audit.py --assets /tmp/rag-local-assets > build/cross-domain-replay.json
```

This invokes only [pinned public Qwen3.5-0.8B Q4_0 and llama.cpp b12359](../local-generation-smoke/sources.json)
on loopback, without tools or paid resources.
