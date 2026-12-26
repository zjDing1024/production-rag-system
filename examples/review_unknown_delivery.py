"""Reproduce two indistinguishable sender crashes against an opaque receiver."""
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

CRASH = 18


def worker(sender, key, phase, receiver=None):
    def deliver(release_key, body):
        if phase == "before":
            os._exit(CRASH)
        if phase == "after":
            queue.receive(receiver, release_key, body, deduplicate=False)
            os._exit(CRASH)
        raise RuntimeError("opaque recovery called transport")

    try:
        queue.dispatch(sender, key, deliver, retry_safe=False)
    except queue.DeliveryUnknown:
        print("unknown")


def sender_state(sender):
    with closing(sqlite3.connect(sender)) as db:
        return db.execute(
            "SELECT key,body,attempts,receipt,retry_safe,unknown FROM releases "
            "JOIN outbox USING(key) JOIN retry_contract USING(key)"
        ).fetchone()


def effects(receiver):
    with closing(sqlite3.connect(receiver)) as db:
        return db.execute("SELECT count(*) FROM effects").fetchone()[0]


def replay():
    run = runpy.run_path(str(ROOT / "experiments/sqlite-paper-transfer-v1/replay.py"))["run_case"]
    decision = run("late_recovery")["result"]
    states, rows = [], []
    for phase, expected_effects in (("before", 0), ("after", 1)):
        with TemporaryDirectory() as root:
            sender, receiver = (Path(root) / f"{name}.sqlite" for name in ("sender", "receiver"))
            queue.initialize(sender, receiver)
            key = queue.stage(sender, "formal-table-demo", decision)

            def launch(mode, *args):
                return subprocess.run([sys.executable, "-B", __file__, "--worker",
                                       str(sender), key, mode, *args], capture_output=True,
                                      text=True, timeout=30)

            initial = launch(phase, str(receiver))
            if initial.returncode != CRASH:
                raise RuntimeError((initial.returncode, initial.stderr))
            before = sender_state(sender)
            states.append(before)
            if before[2:] != (1, None, 0, 0) or effects(receiver) != expected_effects:
                raise RuntimeError("unexpected interruption trace")
            for _ in range(2):
                recovery = launch("recover")  # no receiver path or status access
                recovery.check_returncode()
                if (recovery.stdout.strip() != "unknown" or
                        sender_state(sender) != before[:-1] + (1,) or
                        effects(receiver) != expected_effects):
                    raise RuntimeError("recovery changed the outcome or retried")
            rows.append({"crash": phase, "reserved_attempts": 1, "sender_receipt": None,
                         "observed_recipient_writes": expected_effects,
                         "after_two_restarts": "unknown", "new_transport_calls": 0})
    if states[0] != states[1]:
        raise RuntimeError("sender states differ")
    return rows


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(*sys.argv[2:])
    elif len(sys.argv) == 1:
        print(json.dumps(replay(), indent=2))
    else:
        raise SystemExit("Run without arguments for the two interruption cases.")
