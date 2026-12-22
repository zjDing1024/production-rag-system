# One citation, one SQLite catalog revision

This opt-in path feeds the existing [paper citation Agent](../paper-agent-integration-v1/README.md)
from a real temporary SQLite WAL catalog. No generator, service, downloads, or
changes to the previous frozen implementation.

```sh
python -B experiments/sqlite-paper-agent-v1/replay.py --case latest_restart
python -B experiments/sqlite-paper-agent-v1/replay.py --case migrating_conflict
python -B experiments/sqlite-paper-agent-v1/replay.py --check
```

## Reproduce the failure boundary

The same three row IDs appear in both revisions; the writer commits after
the first page. In the migrating-conflict case, the left/right disagreement
moves across the page boundary. Taking page one from A and page two from B
would hide both conflicting values. The Agent never makes that splice: the
first attempt records `[1, 1]`, the fresh head observes 2, and the stale attempt
ranks and renders zero times. The retry starts at page one and records
`[2, 2]`; the full second revision still has a conflict and does not release.
Under stable, agreeing evidence the same citation is released at revision 1
and at revision 2. The positive restart case publishes only revision 2.

## Contract and evidence

1. Pin a deferred read transaction and read the operator-maintained head and
   expected row count under that snapshot. A writer must atomically replace
   rows and advance the revision; head identity is not a content signature.
2. Collect bounded, ordered pages. Check both terminal cursor and exact count
   before building the index. A clean-looking page one cannot hide a later
   reviewed conflict or a missing row behind its own matching hash.
3. Apply existing scope, reviewed-value consistency, and exact PDF locator
   checks. Internal candidates cannot bypass the outer publication boundary.
4. In latest mode, use fresh connections before and after the internal
   candidate. Discard a stale attempt and retry from page one once.
   In as-of mode, label a release with the pinned entry revision.

Ten controlled runs: four release and six stop, with real commits between
pages in the change cases. See [actual receipts](report.json), including both
revisions, observed versus expected coverage, count and cursor terminal state,
retrieval/ranking/render calls and each attempt's release flag. These are
authored fault controls and operational checks, not a production incident or
evidence of performance. A writer could commit after the final comparison;
latest means latest at the last independent read, not at delivery. As-of
does not expose a historical archive. This trusts the operator and a single
bounded catalog with monotonic revisions, not arbitrary readers or writers.

Study sources: [SQLite isolation](https://sqlite.org/isolation.html) and
[WAL](https://sqlite.org/wal.html) ([public domain dedication](https://sqlite.org/copyright.html)).
SQLite is exercised through Python's standard library; analysis and adapter
are original. The public MuSiQue PDF pointer follows the previous reviewed
fixture; the deliberately contradictory values are synthetic.
