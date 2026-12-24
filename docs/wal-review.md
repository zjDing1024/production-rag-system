# Review the offline WAL release boundary

From a clean checkout, run `python -B examples/review_wal_release.py`. The
three traces run against temporary SQLite databases; they aren't printed from
a saved receipt. Each attempt column shows snapshot revision, number of
renders, and whether the response was returned for release.

| Case | Why it releases or stops |
| --- | --- |
| `migrating_conflict` | A writer moves the conflict between pages. The first snapshot becomes stale before render, and the full reread finds the conflict. No render or release. |
| `late_recovery` | Revision 1 already rendered when the head advances. Discard it, rescan, and return the candidate from revision 2 only. |
| `late_removal` | Same stale render, but revision 2 no longer contains the requested edition and split. A stable reread is not a reason to release unsupported content. |

The separate, stricter acceptance checks reproduce the entire pinned receipts:

```sh
python -B experiments/sqlite-paper-agent-v1/replay.py --check
python -B experiments/sqlite-paper-transfer-v1/replay.py --check
```

These checks compare bytes. Only the two matching report paths are pinned to
LF using [Git's text attributes](https://git-scm.com/docs/gitattributes);
checkout settings must not manufacture trace drift. Neither report is updated
to fix checkout line endings. Git source is
[GPL-2.0](https://github.com/git/git/blob/master/COPYING).

In [SQLite](https://sqlite.org/lang_transaction.html#deferred_immediate_and_exclusive_transactions),
a deferred transaction does not acquire the read snapshot until the first
database read, here the first head SELECT. The second head observation on a
rendered latest-mode attempt isn't a transaction with the consumer. “Release”
in this example means a returned publication field, not a network side effect
or an exactly-once delivery guarantee.
[SQLite is public domain](https://sqlite.org/copyright.html). No external code
or model is incorporated.
