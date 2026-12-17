"""Compare rank-limited evidence, reviewed preflight, and bounded enumeration."""
import json
from dataclasses import asdict, dataclass
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from rag_foundation.corpus import Chunk, digest
from rag_foundation.retrieval import BM25
from rag_foundation.scoped_pipeline import ClaimIndex, chunks_fingerprint
from rag_foundation.scope_gate import Scope

SCOPE = Scope("documentation", "SQLite RENAME TABLE",
              "foreign_keys=OFF;legacy_alter_table=OFF", "3.26+")
LEGACY = Scope("documentation", SCOPE.subject,
               "foreign_keys=OFF;legacy_alter_table=ON", SCOPE.version)
URL = "https://www.sqlite.org/lang_altertable.html#alter_table_rename"
QUERY = "SQLite RENAME TABLE foreign_keys OFF legacy_alter_table OFF child foreign key target"
CANDIDATE = "renamed_parent"


@dataclass(frozen=True)
class Record:
    id: str
    scope: Scope
    text: str
    value: str | None


BASE = (
    Record("a", SCOPE, QUERY + ": renamed_parent after rename.", CANDIDATE),
    Record("b", SCOPE, QUERY + " becomes renamed_parent on SQLite 3.26+.", CANDIDATE),
)
AGREE = Record("c", SCOPE, "Referenced identifier becomes renamed_parent.", CANDIDATE)
DISAGREE = Record("c", SCOPE, "Referenced identifier stays parent.", "parent")
OTHER = Record("d", LEGACY, "Referenced identifier stays parent.", "parent")
UNREVIEWED = Record("c", SCOPE, "Referenced identifier becomes renamed_parent.", None)


def oracle(fk, legacy):
    with sqlite3.connect(":memory:") as db:
        db.execute(f"PRAGMA foreign_keys={fk}")
        db.execute(f"PRAGMA legacy_alter_table={legacy}")
        actual = tuple(db.execute("PRAGMA " + flag).fetchone()[0]
                       for flag in ("foreign_keys", "legacy_alter_table"))
        if actual != (fk, legacy):
            raise RuntimeError(f"could not set flags: {actual}")
        db.execute("CREATE TABLE parent(id INTEGER PRIMARY KEY)")
        db.execute("CREATE TABLE child(pid INTEGER REFERENCES parent(id))")
        db.execute("ALTER TABLE parent RENAME TO renamed_parent")
        return db.execute("PRAGMA foreign_key_list(child)").fetchone()[2]


def snapshot_receipt(fetch, scope, snapshot, expected_ids, budget):
    seen, cursors, values = set(), set(), set()
    reviewed = pages = 0
    cursor = None
    done = False
    reason = "page_budget"
    for _ in range(budget):
        cursors.add(cursor)
        version, items, next_cursor = fetch(cursor)
        pages += 1
        ids = {r.id for r in items}
        if version != snapshot:
            reason = "snapshot_changed"
            break
        if (len(ids) != len(items) or ids & seen or not ids <= expected_ids
                or any(r.scope != scope for r in items)):
            reason = "invalid_membership"
            break
        seen.update(ids)
        checked = [r.value for r in items if r.value is not None]
        reviewed += len(checked)
        values.update(checked)
        if next_cursor is None:
            done = seen == expected_ids
            reason = "exhausted" if done else "manifest_mismatch"
            break
        if next_cursor in cursors:
            reason = "repeated_cursor"
            break
        cursor = next_cursor
    if len(values) > 1:
        status = "conflict"
    elif done and seen and reviewed == len(seen):
        status = "consistent"
    else:
        status = "unknown"
        if done:
            reason = "missing_review" if seen else "empty_scope"
    return dict(status=status, reason=reason, enumeration_complete=done,
                reviewed_count=reviewed, observed_count=len(seen),
                expected_count=len(expected_ids), pages=pages,
                observed_ids=sorted(seen))


def reviewed_index(records):
    chunks, entries = [], []
    for r in records:
        sha = digest(r.text.encode())
        chunks.append(Chunk(r.id, r.id, r.id, r.text, URL, sha, "public-domain",
                            0, len(r.text), 1, 1))
        claim = None
        if r.value is not None:
            pos = r.text.index(r.value)
            claim = dict(reviewed=True, chunk_text_sha256=sha, value_type="string",
                         unit="identifier", value=r.value, start_char=pos,
                         end_char=pos + len(r.value), quote=r.value)
        entries.append(dict(chunk_id=r.id, scope=asdict(r.scope), claim=claim))
    return ClaimIndex(chunks, dict(schema_version=1, complete=True,
                                   chunks_sha256=chunks_fingerprint(chunks), entries=entries))


def run():
    if sqlite3.sqlite_version_info < (3, 26):
        raise RuntimeError("SQLite >= 3.26 required")
    cases = {
        "agree": (AGREE, (1, (AGREE,), None), 2, "consistent"),
        "conflict": (DISAGREE, (1, (DISAGREE,), None), 2, "conflict"),
        "budget": (DISAGREE, (1, (DISAGREE,), None), 1, "unknown"),
        "unreviewed": (UNREVIEWED, (1, (UNREVIEWED,), None), 2, "unknown"),
        "duplicate": (AGREE, (1, (BASE[0],), None), 2, "unknown"),
        "missing": (AGREE, (1, (), None), 2, "unknown"),
        "new_snapshot": (DISAGREE, (2, (DISAGREE,), None), 2, "unknown"),
        "cursor_cycle": (AGREE, (1, (AGREE,), "p2"), 2, "unknown"),
        "wrong_scope": (AGREE, (1, (OTHER,), None), 2, "unknown"),
        "out_of_scope": (None, None, 2, "consistent"),
    }
    rows = []
    for name, (third, next_page, budget, gold) in cases.items():
        physical = BASE + ((third,) if third else ()) + (OTHER,)
        index = reviewed_index(physical)
        pack = tuple(h.chunk.id for h in BM25(list(index.chunks)).search(QUERY, 2))
        if pack != ("a", "b"):
            raise AssertionError(f"pack not frozen: {pack!r}")
        # Inventory is supplied by the writer, not inferred from returned pages.
        inventory = frozenset(("a", "b", "c") if third else ("a", "b"))
        def fetch(cursor):
            return (1, BASE, "p2" if third else None) if cursor is None else next_page
        scope = snapshot_receipt(fetch, SCOPE, 1, inventory, budget)
        preflight = index.assess(SCOPE, scan_limit=2 if name == "budget" else 8)
        rows.append(dict(case=name, pack=pack, cited=["a", "b"], candidate=CANDIDATE,
                         expected=gold, pack_only="consistent", preflight=preflight,
                         snapshot=scope))
    return dict(sqlite=sqlite3.sqlite_version, model_calls=0, rankings=len(rows),
                oracle={f"{fk}/{legacy}": oracle(fk, legacy)
                        for fk in (0, 1) for legacy in (0, 1)}, cases=rows)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
