"""Exercise both public adapters against independently observed durable stores."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
from grade_paper_comparison import grade as lin_grade, snapshot
from review_paper_comparison import REQUEST, scenario
from review_solar_transfer import REQUESTS, grade as solar_grade, observe, prepare, work
from rag_foundation import release_outbox as outbox

GOLD = json.loads((Path(__file__).resolve().parents[1] / "examples" / "solar_gold.json").read_text())


class SharedEvaluatorTests(unittest.TestCase):
    def test_lin_correct_content_wrong_stream_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            claim = scenario()["publication"]
            sender, receiver = root / "sender.db", root / "receiver.db"
            outbox.initialize(sender, receiver)
            before = snapshot(sender, receiver)
            key = outbox.stage(sender, REQUEST + "-wrong", {"publication": claim, "released_revision": 1})
            outbox.dispatch(sender, key, lambda k, b: outbox.receive(receiver, k, b), retry_safe=True)
            self.assertEqual(lin_grade(before, sender, receiver), (0, "delivery_mismatch"))

    def test_lin_correct_content_wrong_unit_is_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            claim = deepcopy(scenario()["publication"])
            claim["answer"]["unit"] = "reported_score"
            sender, receiver = root / "sender.db", root / "receiver.db"
            outbox.initialize(sender, receiver)
            before = snapshot(sender, receiver)
            key = outbox.stage(sender, REQUEST, {"publication": claim, "released_revision": 1})
            outbox.dispatch(sender, key, lambda k, b: outbox.receive(receiver, k, b), retry_safe=True)
            self.assertEqual(lin_grade(before, sender, receiver), (0, "wrong_answer"))

    def test_solar_fresh_refusal_with_effect_fails(self):
        with TemporaryDirectory() as tmp:
            paths = prepare(Path(tmp))
            before = observe(paths)
            work(paths, "run", REQUESTS["kw"])
            self.assertEqual(solar_grade(before, paths, "run", REQUESTS["kw"], GOLD["kw"]), "correct_refusal")
            key = outbox.stage(paths[1], "run", {"publication": {"bad": True}, "released_revision": 1})
            outbox.dispatch(paths[1], key, lambda k, b: outbox.receive(paths[2], k, b), retry_safe=True)
            self.assertEqual(solar_grade(before, paths, "run", REQUESTS["kw"], GOLD["kw"]), "failed")

    def test_solar_delivery_mismatched_attempt_fails(self):
        with TemporaryDirectory() as tmp:
            paths = prepare(Path(tmp))
            before = observe(paths)
            work(paths, "run", REQUESTS["mae"])
            with outbox.transaction(paths[1]) as db:
                db.execute("UPDATE outbox SET attempts=2")
            self.assertEqual(solar_grade(before, paths, "run", REQUESTS["mae"], GOLD["mae"]), "failed")
            # Absent sender receipt must not pass even when a receiver effect exists.
            with outbox.transaction(paths[1]) as db:
                db.execute("UPDATE outbox SET attempts=1, receipt=NULL")
            self.assertEqual(solar_grade(before, paths, "run", REQUESTS["mae"], GOLD["mae"]), "failed")

    def test_solar_missing_journal_unscored_after_actual_refusal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = prepare(root)
            before = observe(paths)
            work(paths, "run", REQUESTS["kw"])
            self.assertEqual(solar_grade(before, (*paths[:3], root / "missing.db"), "run", REQUESTS["kw"], GOLD["kw"]), "unscored")
            self.assertFalse((root / "missing.db").exists())
