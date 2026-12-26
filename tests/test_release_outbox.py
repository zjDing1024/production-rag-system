import importlib.util
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from rag_foundation import release_outbox as queue


class ReleaseOutboxTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.sender, self.receiver = root / "sender", root / "receiver"
        queue.initialize(self.sender, self.receiver)
        self.decision = {"released_revision": 2, "publication": {"answer": 568}}

    def test_atomic_stage(self):
        with queue.transaction(self.sender) as db:
            db.execute("CREATE TRIGGER reject BEFORE INSERT ON outbox "
                       "BEGIN SELECT RAISE(ABORT,'injected'); END")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected"):
            queue.stage(self.sender, "resource", self.decision)
        with queue.transaction(self.sender) as db:
            for table in ("releases", "outbox"):
                self.assertEqual(db.execute(f"SELECT count(*) FROM {table}").fetchone(), (0,))

    def test_stage_rejects_unreleased(self):
        with self.assertRaisesRegex(ValueError, "no released publication"):
            queue.stage(self.sender, "resource", {"released_revision": None, "publication": None})
        with queue.transaction(self.sender) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM outbox").fetchone(), (0,))

    def test_same_key_cannot_change_body(self):
        key = queue.stage(self.sender, "resource", self.decision)
        self.assertEqual(queue.stage(self.sender, "resource", self.decision), key)
        with self.assertRaisesRegex(ValueError, "changed payload"):
            queue.stage(self.sender, "resource", dict(self.decision, publication={"answer": 561}))
        self.assertNotEqual(queue.stage(self.sender, "other-resource", self.decision), key)
        self.assertEqual(queue.receive(self.receiver, key, "original"), 1)
        with self.assertRaisesRegex(ValueError, "changed payload"):
            queue.receive(self.receiver, key, "changed")
        with queue.transaction(self.receiver) as db:
            self.assertEqual(db.execute("SELECT receipt,body FROM effects").fetchall(),
                             [(1, "original")])
            self.assertEqual(db.execute("SELECT receipt,body FROM inbox").fetchall(),
                             [(1, "original")])

    def test_confirmed_dispatch_is_not_sent_again(self):
        key = queue.stage(self.sender, "resource", self.decision)
        self.assertEqual(queue.dispatch(self.sender, key, lambda k, b: 7, retry_safe=False), 7)
        self.assertEqual(queue.dispatch(self.sender, key, lambda *_: self.fail("resent"), retry_safe=False), 7)
        with queue.transaction(self.sender) as db:
            self.assertEqual(db.execute("SELECT attempts FROM outbox").fetchone(), (1,))

    def test_real_restart_with_and_without_recipient_dedup(self):
        path = Path(__file__).resolve().parents[1] / "examples/review_outbox.py"
        spec = importlib.util.spec_from_file_location("review_outbox", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for case, receipts in (("dedup", [1]), ("no-dedup", [1, 2])):
            with self.subTest(case=case):
                report = module.replay(case)
                self.assertIsNone(report["lost_ack"]["sender_receipt"])
                self.assertEqual(report["after_restart"]["recipient_receipts"], receipts)
                self.assertEqual(report["after_restart"]["sender_receipt"], receipts[-1])

    def test_opaque_reservation_cannot_be_upgraded(self):
        key = queue.stage(self.sender, "resource", self.decision)

        def broken(*_):
            raise TimeoutError("unknown transport result")

        with self.assertRaises(TimeoutError):
            queue.dispatch(self.sender, key, broken, retry_safe=False)
        for retry_safe in (True, False):
            with self.assertRaises(queue.DeliveryUnknown):
                queue.dispatch(self.sender, key, lambda *_: self.fail("resent"), retry_safe=retry_safe)
        with queue.transaction(self.sender) as db:
            self.assertEqual(db.execute("SELECT attempts,receipt FROM outbox").fetchone(), (1, None))
            self.assertEqual(db.execute("SELECT retry_safe,unknown FROM retry_contract").fetchone(),
                             (0, 1))

    def test_legacy_pending_attempt_without_contract_is_held(self):
        key = queue.stage(self.sender, "resource", self.decision)
        with queue.transaction(self.sender) as db:
            db.execute("UPDATE outbox SET attempts=1 WHERE key=?", (key,))
        with self.assertRaises(queue.DeliveryUnknown):
            queue.dispatch(self.sender, key, lambda *_: self.fail("resent"), retry_safe=True)
        with queue.transaction(self.sender) as db:
            self.assertEqual(db.execute("SELECT retry_safe,unknown FROM retry_contract").fetchone(),
                             (0, 1))

    def test_new_opaque_delivery_can_confirm(self):
        key = queue.stage(self.sender, "resource", self.decision)
        received = queue.dispatch(
            self.sender, key, lambda k, b: queue.receive(self.receiver, k, b, deduplicate=False),
            retry_safe=False)
        self.assertEqual(received, 1)
        with queue.transaction(self.sender) as db:
            self.assertEqual(db.execute("SELECT attempts,receipt FROM outbox").fetchone(), (1, 1))
