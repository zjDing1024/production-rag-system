"""SQLite release queue and a separate, synthetic idempotent recipient.

Single-dispatcher demonstration; not a real transport or an exactly-once claim.
"""
from contextlib import closing, contextmanager
import hashlib
import json
import sqlite3

SENDER = """
CREATE TABLE IF NOT EXISTS releases (key TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
    key TEXT PRIMARY KEY REFERENCES releases(key), attempts INTEGER NOT NULL DEFAULT 0,
    receipt INTEGER
);
CREATE TABLE IF NOT EXISTS retry_contract (
    key TEXT PRIMARY KEY REFERENCES outbox(key),
    retry_safe INTEGER NOT NULL CHECK(retry_safe IN (0,1)),
    unknown INTEGER NOT NULL DEFAULT 0 CHECK(unknown IN (0,1))
);
"""
RECEIVER = """
CREATE TABLE IF NOT EXISTS effects (
    receipt INTEGER PRIMARY KEY, key TEXT NOT NULL, body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inbox (
    key TEXT PRIMARY KEY, body TEXT NOT NULL, receipt INTEGER NOT NULL REFERENCES effects(receipt)
);
"""


@contextmanager
def transaction(path):
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def initialize(sender, receiver):
    for path, ddl in ((sender, SENDER), (receiver, RECEIVER)):
        with closing(sqlite3.connect(path)) as db:
            db.executescript(ddl)


def stage(sender, stream, decision):
    """Stage only a returned candidate; atomically commit intent and its queue row."""
    publication = decision["publication"]
    revision = decision["released_revision"]
    if publication is None or type(revision) is not int or revision < 1:
        raise ValueError("no released publication")
    identity = json.dumps([stream, revision], separators=(",", ":"))
    key = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    body = json.dumps(publication, sort_keys=True, separators=(",", ":"), allow_nan=False)
    with transaction(sender) as db:
        existing = db.execute("SELECT body FROM releases WHERE key=?", (key,)).fetchone()
        if existing is not None:
            if existing != (body,):
                raise ValueError("changed payload for existing release key")
        else:
            db.execute("INSERT INTO releases VALUES (?,?)", (key, body))
            db.execute("INSERT INTO outbox (key) VALUES (?)", (key,))
    return key


def receive(receiver, key, body, *, deduplicate=True):
    """Commit the visible effect and receipt in the same recipient transaction."""
    with transaction(receiver) as db:
        if deduplicate:
            existing = db.execute("SELECT body,receipt FROM inbox WHERE key=?", (key,)).fetchone()
            if existing is not None:
                if existing[0] != body:
                    raise ValueError("changed payload for existing recipient key")
                return existing[1]
        receipt = db.execute("INSERT INTO effects (key,body) VALUES (?,?)", (key, body)).lastrowid
        if deduplicate:
            db.execute("INSERT INTO inbox VALUES (?,?,?)", (key, body, receipt))
        return receipt


class DeliveryUnknown(RuntimeError):
    """No receipt and no established contract permitting another attempt."""


def dispatch(sender, key, deliver, *, retry_safe):
    """Persist a retry contract before sending; hold ambiguous opaque deliveries."""
    if type(retry_safe) is not bool:
        raise ValueError("retry_safe must be explicit")
    with transaction(sender) as db:
        body, receipt, attempts = db.execute(
            "SELECT body,receipt,attempts FROM releases JOIN outbox USING(key) WHERE key=?", (key,)
        ).fetchone()
        if receipt is not None:
            return receipt
        db.execute("INSERT OR IGNORE INTO retry_contract (key,retry_safe) VALUES (?,?)",
                   (key, retry_safe and attempts == 0))
        original_safe, unknown = db.execute(
            "SELECT retry_safe,unknown FROM retry_contract WHERE key=?", (key,)
        ).fetchone()
        hold = bool(unknown or (attempts and not (original_safe and retry_safe)))
        if hold:
            db.execute("UPDATE retry_contract SET unknown=1 WHERE key=?", (key,))
        else:
            db.execute("UPDATE outbox SET attempts=attempts+1 WHERE key=?", (key,))
    if hold:
        raise DeliveryUnknown("outcome unknown; no automatic retry")
    receipt = deliver(key, body)
    if type(receipt) is not int or receipt < 1:
        raise ValueError("invalid receipt")
    with transaction(sender) as db:
        db.execute("UPDATE outbox SET receipt=? WHERE key=?", (receipt, key))
    return receipt
