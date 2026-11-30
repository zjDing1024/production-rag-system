# Cross-source proof: CPython autocommit and SQLite foreign-key PRAGMA

Run from the repository root without a model, network, or database:

```bash
python -B experiments/sqlite-joint-premises-v1/replay.py --case both
python -B experiments/sqlite-joint-premises-v1/replay.py --case wrong-packed-premise
python -B experiments/sqlite-joint-premises-v1/replay.py --check
```

Question: with the two fixed source releases below, if foreign-key enforcement
is initially OFF, can setting it ON immediately after a successful
`sqlite3.connect(..., autocommit=False)` enable it? **No for these conditions.**
This is an offline answer from a pre-reviewed compound rule, not a model or
an Agent executing the statement.

Two independent source premises are required:

1. [CPython 3.13.0 sqlite3 docs](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/Doc/library/sqlite3.rst#L2664-L2672)
   restrict the Python premise to implicit opening of a transaction in this mode.
   [Constructor source](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/Modules/_sqlite/connection.c#L334-L340)
   verifies an actual BEGIN before successful return, not a SQLite PRAGMA effect.
2. [SQLite 3.46.1 PRAGMA source](https://github.com/sqlite/sqlite/blob/f3d536d37825302e31ed0eddd811c689f38f85a3/src/pragma.c#L1136-L1162)
   masks changes to the foreign-key enforcement flag in an active transaction;
   it says nothing about the Python constructor. Independently,
   [the deferral flag](https://github.com/sqlite/sqlite/blob/f3d536d37825302e31ed0eddd811c689f38f85a3/src/pragma.h#L267-L271)
   is distinct from [the enforcement flag](https://github.com/sqlite/sqlite/blob/f3d536d37825302e31ed0eddd811c689f38f85a3/src/pragma.h#L303-L308).
   Deferral evidence is valid optional context, not evidence of the requested
   enforcement effect.

Original summaries only. The [source manifest](source-manifest.json) includes
pinned whole-file hashes, the [PSF license](https://github.com/python/cpython/blob/60403a5409ff2c3f3b07dd2ca91a7a3e096839c7/LICENSE)
and [SQLite's official public-domain declaration](https://sqlite.org/copyright.html).
The conflict row is synthetic and clearly marked, not an upstream quote.

## Replay outcomes

The opt-in `rag_foundation.joint_evidence.JointEvidence` API binds exactly two
operator-reviewed typed premise scopes, checks both for exact values,
catalog completeness and contradictions before ranking, then runs actual
BM25 top-1 per passing role with pinned citation locators. The proof exposes
both witnesses only when both are assigned to the correct typed roles. The
optional context has a separately reviewed scope and does not count as a premise.

| Fixed case | Result | Real BM25 ranks |
| --- | --- | ---: |
| Both required records | Admit, answer false, two exact source locators | 3 |
| Remove only CPython | No matching scope, no answer | 0 |
| Remove only SQLite effect | No matching scope, no answer | 0 |
| Assign already packed deferral citation as enforcement effect | Wrong premise, no answer | 3 |
| Explicit mode True, outside this registered rule | Unsupported mode, no answer | 0 |
| Synthetic same-scope contrary value | Reviewed conflict, no answer | 0 |

The positive and wrong-assignment traces have identical eligible context.
A presence-only citation check would accept that deferral ID, but verifying its
assigned premise rejects it. A stop always returns null (no answer), never
a false answer with missing evidence. Four controls stop before ranking; the
wrong-packed assignment stops after ranking. Six total ranking operations
(two required and one optional in each of those two rows); zero model calls.
[Oracle](oracle.json) · [exact replay report](report.json).
This is one authored compound question with controlled variations, not general
language inference, semantic entailment, or an accuracy estimate. Initial OFF
is an explicit premise, not a claim about every SQLite build's defaults.

## Optional version-separated runtime observation

```bash
python3.12 -B experiments/sqlite-joint-premises-v1/runtime_probe.py
```

The separate script uses only fixed operations on two fresh in-memory SQLite
connections, reads back the flag and exits. Requires Python 3.12+.
It never accepts SQL or a DB path, and is not called by the API or CI. In both
measured local environments
([Python 3.12.14 / SQLite 3.53.1](runtime-python312.json),
[Python 3.13.5 / SQLite 3.46.1 alt1](runtime-python313.json)),
initial OFF remained OFF for False mode (transaction already open), and OFF
became ON for True mode (no initial transaction). This is flag readback, not
a data-integrity or performance test; neither runtime is the exact pinned
CPython 3.13.0 plus unmodified SQLite binary pair. The observed True result
is separate from the workflow's intentional no-answer for that mode.
