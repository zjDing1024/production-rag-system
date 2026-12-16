# FULL JOIN answer contract with SQLite as the executable oracle

An answer claims both the availability of FULL OUTER JOIN in SQLite 3.39.0
and the result of projecting the left column after a FULL JOIN ON TRUE:
empty left table, one SQL NULL row on the right. Expected output is **one
row with SQL NULL**. The matched LEFT JOIN control instead returns zero rows.

- The [3.39.0 release notes](https://www.sqlite.org/releaselog/3_39_0.html)
  establish the version boundary but do not establish the result.
- The [SELECT manual](https://www.sqlite.org/lang_select.html#fromclause)
  describes unmatched-row null extension. The version-pinned
  [upstream regression 1.2](https://github.com/sqlite/sqlite/blob/version-3.39.0/test/joinH.test#L16-L29)
  independently documents the specific result, **within the same upstream
  project**. Either suffices for the behavior premise on this question; these
  are not two independent organizations or two necessary votes.
- SQLite source is [public domain](https://www.sqlite.org/copyright.html).
  This experiment uses original summaries and in-memory SQL. It does not
  redistribute upstream source, regression code, or page text. Contradictions
  are explicitly synthetic and not cited as official.

## Reproduce

Python stdlib; linked SQLite **3.39.0+** required. No network, model, or
external DB at replay time. SQL statements are fixed, never read from an
answer or from a source. Serving defaults are unchanged.

```sh
python -I -S -B experiments/sqlite-full-join-contract-v1/replay.py --check
python -I -S -B experiments/sqlite-full-join-contract-v1/replay.py --case conflict_below_pack
python -I -S -B experiments/sqlite-full-join-contract-v1/replay.py --case same_conflict_at_k3
PYTHONPATH=src python -B -m unittest discover -s tests -p test_sqlite_full_join_contract.py
```

## Matched offline result

Reuse the project's BM25 and reviewed citation coverage checker. Sixteen
authored candidates share the same controlled question, each ranked once.
The fixed SQL oracle uses a separate in-memory database. Only the audited
gate changes; no model runs or generated labels. A typed answer comparison
distinguishes JSON null from the literal string "NULL", and a numeric row
count from a boolean.

| Gate | Accept | False accept (of 10) | False reject (of 6) |
| --- | ---: | ---: | ---: |
| Cited IDs appear in the packed context | 14 | 9 | 1 |
| Required alternatives, packed conflicts, strict extras, typed answer | 6 | 1 | 1 |
| Same contract plus exhaustive reviewed fixture conflict scan | 5 | 0 | 1 |

- With the *same* index and response, the synthetic conflicting record ranks
  third. At top-2 the packed gate falsely accepts; at top-3 it stops even
  though the response never cites the conflicting record. A distinct LEFT
  JOIN excerpt does not create a same-scope conflict. Citing it as FULL JOIN
  evidence fails.
- A valid reviewed candidate with a required witness omitted at top-1 is
  counted as a false rejection relative to the full index. The gate correctly
  stops rather than emitting a citation the model could not see.
- The last policy examines 40 reviewed fixture entries across the 16 cases.
  It has privileged labels for exactly these fixtures. It does **not** infer
  contradictions in natural language, guarantee catalog completeness or show
  better answer quality on unseen questions. The one SQL result is scoped to
  the exact fixture, not general SQL validation. No timing or latency claim.

[Cases](fixtures.py) · [Frozen receipt](report.json)

## Runtime verification

Replayed the same receipt with SQLite 3.55.0 and with the original 3.39.0
amalgamation, compiled locally as a temporary library with extension loading
disabled. For 3.39.0, the amalgamation SHA3-256 and runtime source ID both
matched the [official release record](https://www.sqlite.org/releaselog/3_39_0.html).
Pinned source ID: `2022-06-25 14:57:57 14e166f40dbfa6e055543f8301525f2ca2e96a02a57269818b9e69e162e98918`.
No compiled library is part of the repo.
