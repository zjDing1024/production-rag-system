"""Read real WAL pages through the existing reviewed-snapshot receipt."""
from contextlib import closing
import json
from pathlib import Path
import runpy
import sqlite3
from tempfile import TemporaryDirectory

prior = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                           "snapshot-scope-v1/replay.py"))
Scope, Record, receipt = (prior[k] for k in ("Scope", "Record", "snapshot_receipt"))
SCOPE = Scope("documentation", "fixture", "reviewed scalar", "v1")
IDS = frozenset(("a", "b", "c"))
PAGE = """
WITH page AS (
    SELECT id, value FROM claims WHERE scope = :scope AND id > :after
    ORDER BY id LIMIT 3
)
SELECT meta.revision, page.id, page.value FROM meta
LEFT JOIN page ON 1 = 1 WHERE meta.scope = :scope ORDER BY page.id
"""


def read_page(db, after=""):
    rows = db.execute(PAGE, {"scope": SCOPE.key, "after": after}).fetchall()
    if not rows:
        raise RuntimeError("missing snapshot metadata")
    revision = rows[0][0]
    records = tuple(Record(i, SCOPE, v, v) for _, i, v in rows if i is not None)
    return revision, records[:2], records[1].id if len(records) > 2 else None


def release(inspection, mode, snapshot, head, render):
    """One bounded tool-to-release step; render is an injected stub in the replay."""
    if inspection["status"] != "consistent":
        return inspection["status"]
    if mode == "latest" and snapshot != head:
        return "stale"
    render()
    return "released"


def scenario(old, new, strategy):
    with TemporaryDirectory() as tmp:
        dbfile = Path(tmp) / "reviews.db"
        with closing(sqlite3.connect(dbfile, isolation_level=None)) as writer:
            journal = writer.execute("PRAGMA journal_mode=WAL").fetchone()[0]
            if journal != "wal":
                raise RuntimeError("WAL unavailable")
            writer.executescript("""CREATE TABLE meta(scope TEXT PRIMARY KEY, revision INTEGER);
                CREATE TABLE claims(scope TEXT, id TEXT, value TEXT, PRIMARY KEY(scope,id));""")
            writer.execute("INSERT INTO meta VALUES(?,1)", (SCOPE.key,))
            writer.executemany("INSERT INTO claims VALUES(?,?,?)",
                               [(SCOPE.key, key, old if key == "c" else "agree")
                                for key in sorted(IDS)])
            uri = dbfile.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as reader:
                if strategy == "pinned":
                    reader.execute("BEGIN DEFERRED")
                first = read_page(reader)
                writer.execute("BEGIN IMMEDIATE")
                writer.execute("UPDATE claims SET value=? WHERE scope=? AND id='c'",
                               (new, SCOPE.key))
                writer.execute("UPDATE meta SET revision=2 WHERE scope=?", (SCOPE.key,))
                writer.execute("COMMIT")
                head = read_page(writer, "z")[0]
                empty = read_page(reader, "z")
                if strategy == "fresh":
                    first = read_page(reader)
                revisions = []

                def fetch(cursor):
                    page = first if cursor is None else read_page(reader, cursor)
                    revisions.append(page[0])
                    if strategy == "relabel":
                        return (first[0], *page[1:])
                    return page

                inspection = receipt(fetch, SCOPE, first[0], IDS,
                                     1 if strategy == "budget" else 2)
                callbacks = []
                outcomes = {}
                for mode in ("as_of", "latest"):
                    outcomes[mode] = release(inspection, mode, first[0], head,
                                             lambda: callbacks.append(mode))
                return dict(strategy=strategy, first_snapshot=first[0], head=head,
                            actual_page_revisions=revisions, empty_page_revision=empty[0],
                            empty_page_size=len(empty[1]), receipt=inspection,
                            outcomes=outcomes, render_stub_calls=callbacks)


def run():
    return dict(sqlite=sqlite3.sqlite_version, model_calls=0, cases={
        name: [scenario(old, new, s) for s in
               ("pinned", "mixed", "relabel", "fresh", "budget")]
        for name, old, new in (("removed_conflict", "disagree", "agree"),
                               ("added_conflict", "agree", "disagree"))
    })


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
