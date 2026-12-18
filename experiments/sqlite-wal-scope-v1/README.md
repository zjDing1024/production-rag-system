# Same IDs, different review generation

Run from repository root: `python -I -B experiments/sqlite-wal-scope-v1/replay.py`.
The upstream source is [SQLite](https://github.com/sqlite/sqlite) ([public domain](https://sqlite.org/copyright.html)).
[Isolation](https://sqlite.org/isolation.html) and [deferred transactions](https://sqlite.org/lang_transaction.html#deferred_immediate_and_exclusive_transactions) explain why the first SELECT pins a WAL read, not BEGIN DEFERRED alone. No upstream code is copied.

A temporary WAL file is read via a separate read-only connection. Three fixed IDs span two pages, only the third review changes, and the writer atomically commits the review and generation after page one. A single SQL statement binds the page to its revision even when the page is empty. The earlier pagination receipt now consumes these real pages. The intentionally broken adapter restamps the second read with the cursor's older revision. This is a control, not a supported mode.

| Writer edit | Pinned rev 1 | Truthful mixed read | Broken relabel | Fresh rev 2 | Budget stop |
|---|---|---|---|---|---|
| Remove conflict | conflict | unknown | consistent (wrong for rev 1) | consistent | unknown |
| Add conflict | consistent | unknown | conflict (wrong for rev 1) | conflict | unknown |

See [receipt](report.json) for all ten executions on SQLite 3.55.0. The bounded release step uses a counting renderer stub, not a model: neither truthful mixed nor budget-limited reads reach it. A clear pinned revision can release in as-of mode but not claim to be latest after observing a newer head. The head check is not atomic with delivery, so this does not guarantee latest-at-delivery in an ongoing writer race. No serving default or commercial vector-store behavior is tested or changed.
