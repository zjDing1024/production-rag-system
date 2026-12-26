"""Replay a lost acknowledgment with a fresh sender process and two SQLite files."""
from contextlib import closing
import json
import os
from pathlib import Path
import runpy
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rag_foundation import release_outbox as queue

LOST_ACK = 17


def worker(directory, key, phase, control):
    sender, receiver = (Path(directory) / f"{name}.sqlite" for name in ("sender", "receiver"))

    def deliver(release_key, body):
        receipt = queue.receive(receiver, release_key, body, deduplicate=control == "dedup")
        if phase == "lose-ack":
            os._exit(LOST_ACK)  # receive() committed before returning; sender never sees receipt.
        return receipt

    # The no-dedup branch deliberately supplies a false contract as a negative control.
    print(queue.dispatch(sender, key, deliver, retry_safe=True))


def snapshot(sender, receiver):
    with closing(sqlite3.connect(sender)) as db:
        attempts, ack, key = db.execute("SELECT attempts,receipt,key FROM outbox").fetchone()
    with closing(sqlite3.connect(receiver)) as db:
        effects = db.execute("SELECT receipt,key,body FROM effects ORDER BY receipt").fetchall()
    if any(row[1] != key or row[2] != effects[0][2] for row in effects):
        raise RuntimeError("retry changed key or body")
    return {"attempts": attempts, "sender_receipt": ack, "recipient_effects": len(effects),
            "recipient_receipts": [row[0] for row in effects]}


def replay(control):
    with TemporaryDirectory() as directory:
        sender, receiver = (Path(directory) / f"{name}.sqlite" for name in ("sender", "receiver"))
        run = runpy.run_path(str(ROOT / "experiments/sqlite-paper-transfer-v1/replay.py"))["run_case"]
        decision = run("late_recovery")["result"]
        if decision["released_revision"] != 2:
            raise RuntimeError("upstream did not release revision 2")
        queue.initialize(sender, receiver)
        key = queue.stage(sender, "formal-table-demo", decision)

        def launch(phase):
            return subprocess.run([sys.executable, "-B", __file__, "--worker",
                                   directory, key, phase, control], capture_output=True,
                                  text=True, timeout=30)

        lost = launch("lose-ack")
        if lost.returncode != LOST_ACK:
            raise RuntimeError((lost.returncode, lost.stderr))
        before = snapshot(sender, receiver)
        retry = launch("retry")
        retry.check_returncode()
        after = snapshot(sender, receiver)
        receipt = 1 if control == "dedup" else 2
        if before != {"attempts": 1, "sender_receipt": None, "recipient_effects": 1,
                      "recipient_receipts": [1]}:
            raise RuntimeError(before)
        if after != {"attempts": 2, "sender_receipt": receipt, "recipient_effects": receipt,
                     "recipient_receipts": list(range(1, receipt + 1))}:
            raise RuntimeError(after)
        if int(retry.stdout.strip()) != receipt:
            raise RuntimeError("retry did not return the persisted receipt")
        return {"control": control, "revision": 2, "release_key": key, "lost_ack": before,
                "after_restart": after}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(*sys.argv[2:])
    elif len(sys.argv) == 1:
        print(json.dumps([replay("dedup"), replay("no-dedup")], indent=2))
    else:
        raise SystemExit("Run without arguments for the two controls.")
