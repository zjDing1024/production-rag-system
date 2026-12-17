# Does a retrieval result tell us the scope scan was finished?

Run from the repository root:
```sh
python -I -B experiments/snapshot-scope-v1/replay.py
python -B -m unittest discover -s tests -p test_snapshot_scope.py
```

**Sources.** Qdrant Solutions' [filtered scroll contract](https://api.qdrant.tech/api-reference/points/scroll-points) ([Apache-2.0](https://github.com/qdrant/qdrant/blob/master/LICENSE)) separates ordered enumeration from relevance-ranked retrieval. A continuation offset is not proof that every page is from a single immutable view. This experiment runs no Qdrant server and uses no upstream code. The held-out SQL case follows [SQLite's rename matrix](https://www.sqlite.org/lang_altertable.html#alter_table_rename), introduced in [3.26.0](https://www.sqlite.org/releaselog/3_26_0.html) ([public domain](https://www.sqlite.org/copyright.html)).

**Method.** Freeze the answer and citations. Assert that all ten locally ranked top-2 packs are identical. The authoritative fixture inventory defines expected scope IDs independently of returned pages. Feed the verifier only the scope, expected IDs, snapshot token and page stream with reviewed scalar claims; expected case decisions and SQL stdout are scorer inputs only. Compare with a top-2-only agreement check and the existing real `ClaimIndex.assess` over the local static index. A static view and a transport read are different observations: the former does not claim to validate the latter.

**Observed.** SQLite 3.55.0 returned the renamed FK target in three flag pairs; only `foreign_keys=OFF, legacy_alter_table=ON` retained the old identifier. The snapshot rule returned two consistent, one conflict and seven unknown (open cursor at budget end, review missing, duplicate, missing ID, snapshot mismatch, cursor cycle, wrong scope). Top-2-only agreement would clear all ten; it cannot distinguish the eight not clearable cases. At equal page size the two-record page can be either final or only the first page. Preflight correctly flags the same-scope conflict on its static view and returns unknown on a missing review even with `scope_scan_complete=true`. No model calls or production changes. See [receipt](report.json).

**Boundary.** Clear means *no reviewed scalar conflict in this verified fixture snapshot*, not end-to-end answer authorization. A verified disagreement can survive incomplete enumeration, but a wrong-snapshot row is not a valid witness. The prototype trusts the manifest and reviewed values, does not authenticate a server or discover unknown documents, and does not establish general conflict-detection accuracy or latency.
