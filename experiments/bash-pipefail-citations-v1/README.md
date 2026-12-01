# Bash pipefail: right number, right sources, right roles

Run from the repository root with Python 3.10+ and no model, shell-report
execution, or downloads:

```bash
python -B experiments/bash-pipefail-citations-v1/audit.py --case both
python -B experiments/bash-pipefail-citations-v1/audit.py --case swapped-members
python -B experiments/bash-pipefail-citations-v1/audit.py --check
```

Question: with GNU Bash 5.3 and pipefail enabled, a foreground
`grep -F red </dev/null | true` (no `!` prefix, redirection/grep do not error)
returns **1**. The two premises are distinct: GNU grep 3.12 returns 1 when
no lines are selected, and Bash selects the rightmost nonzero stage status
when pipefail is enabled. The final stage is stipulated to return 0.
A real related Bash negation rule is included as a distractor, but it is not
valid evidence for the pipefail aggregation or grep status.

[GNU Bash pipelines manual](https://www.gnu.org/software/bash/manual/html_node/Pipelines.html#Pipelines)
and [GNU grep exit status manual](https://www.gnu.org/software/grep/manual/html_node/Exit-Status.html#Exit-Status)
are convenient human links. The version evidence comes from the exact
[GNU release archives and member lines](source-manifest.json), not from
the moving HTML pages. The archive/member SHA-256s, precise independent
passages, and manual GFDL 1.3-or-later / source GPLv3-or-later notes are pinned.
The fixture uses original concise summaries only. One synthetic contradiction
has a separately marked synthetic source.

## Deterministic controls

The opt-in replay reuses the reviewed two-premise workflow and real scoped
BM25. It requires exact source IDs for each role, not merely two valid packed
IDs. It emits the reviewed answer only after the required premises pass.
It does **not** execute the example shell command.

| Fixed case | Result |
| --- | --- |
| Both required premises | Answer 1, attach the two correct witnesses |
| Remove grep or Bash separately | Each stops before ranking |
| Same pack and number, swap both valid member IDs | Stops after ranking: wrong role |
| Same pack and number, substitute the real negation excerpt | Stops after ranking: wrong role |
| Pipefail off mode | Outside the registered rule; no answer |
| Synthetic same-scope contradiction | Stops before ranking |

The two same-pack controls carry an independently correct numeric probe (1);
the reported answer is still null. Four controls stop before ranking, two stop
after ranking, one admits. The isolated proof model calls are zero. The
[plan](plan.json) shows all seven outcomes and archive provenance.

## Actual CPU attribution pilot

The [protocol](PROTOCOL.md), source data, role oracle and scorer were frozen
before execution (lock SHA-256
`01bb6b12698cdc40b00daa09d2c9dd3c8fbfa49075981ee3dcb99a27468086cb`).
The model is sent the admitted question with opaque IDs and plain evidence
text, never the planner's role assignment, scopes, required/optional fields,
source URL or search score. Both output roles use the same three-ID enum.
Three cyclic evidence orders and three cyclic enum orders are crossed
independently: **nine actual CPU requests**, all for **the same** question.
The schema names both role fields with symmetric enums; the application
requires explicit distinct packed IDs. An absent or null assignment cannot
fall back to the planner. A genuine model
abstention has separate null-number/empty-map shape.

| Recorded local model metric | Result |
| --- | ---: |
| Numeric value exactly 1 | 9/9 |
| Two distinct IDs that are packed | 9/9 |
| Both IDs mapped to the correct studied evidence roles | 9/9 |
| Number plus both exact roles | 9/9 |
| Abstentions / invalid replies / transport errors | 0 / 0 / 0 |

No model calls are made for the six deterministic stop controls. The nine
requests rotate order, **not** source ID labels or all six possible permutations;
higher-level semantic cues remain in the excerpts and role names. This
one pilot cannot establish general grounding, causal evidence use, or
generalization to other questions. Raw wires and offline comparison are in
[the capture](recorded-live.json). With explicit public assets already prepared
on Linux x86_64, optional repeat:

```bash
python -B experiments/evidence-sufficiency-v1/prepare_assets.py --directory /tmp/rag-local-assets
mkdir -p build
python -B experiments/bash-pipefail-citations-v1/audit.py --assets /tmp/rag-local-assets > build/bash-pipefail-citations.json
```

The runner starts the pinned CPU-only loopback server and does not expose
shell or external tools to the model. Assets and licenses:
[Qwen3.5-0.8B Q4_0 / llama.cpp b12359 pins](../local-generation-smoke/sources.json)
(Apache-2.0 base model / MIT runtime). No paid resources or deployment tested.
