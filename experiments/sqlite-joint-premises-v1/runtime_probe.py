"""Separate fixed SQLite in-memory check; never part of answer or CI replay."""

import json
import platform
import sqlite3
from contextlib import closing


def pragma(db):
    return db.execute("PRAGMA foreign_keys").fetchone()[0]


def check():
    observations = []
    for mode in (True, False):
        with closing(sqlite3.connect(":memory:", autocommit=mode)) as db:
            open_at_connect = db.in_transaction
            initially = pragma(db)
            db.execute("PRAGMA foreign_keys=ON")
            after = pragma(db)
            source = db.execute("SELECT sqlite_source_id()").fetchone()[0]
            observations.append({"autocommit": mode, "transaction_immediately_after_connect": open_at_connect,
                                 "foreign_keys_initial": initially, "foreign_keys_after_set": after})
    expected = [(True, False, 0, 1), (False, True, 0, 0)]
    observed = [(row["autocommit"], row["transaction_immediately_after_connect"],
                 row["foreign_keys_initial"], row["foreign_keys_after_set"]) for row in observations]
    return {"python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "sqlite_source_id": source, "matches_assumed_initial_off_and_expected_behavior": observed == expected,
            "observations": observations}


if __name__ == "__main__":
    print(json.dumps(check(), indent=2, sort_keys=True))
