import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"examples"))
from review_solar_transfer import prepare, work, observe, grade, replay, REQUESTS
from rag_foundation import release_outbox as outbox

GOLD = json.loads((Path(__file__).resolve().parents[1]/"examples"/"solar_gold.json").read_text())


class SolarTransferTest(unittest.TestCase):
    def test_locked_replay(self):
        result = replay()
        self.assertEqual(result["gold_sha256"], "a910a0df65cb377c4895a54c2599be8f557091b80a190f4ae581999ec9ae944b")

    def test_copied_refusal_is_not_current(self):
        with TemporaryDirectory() as d:
            paths = prepare(Path(d))
            before = observe(paths)
            work(paths, "old", REQUESTS["kw"])
            self.assertEqual(grade(before, paths, "new", REQUESTS["kw"], GOLD["kw"]), "failed")

    def test_missing_operand_stops(self):
        with TemporaryDirectory() as d:
            paths = prepare(Path(d))
            with outbox.transaction(paths[0]) as db:
                db.execute("DELETE FROM cells WHERE id='b'")
                db.execute("UPDATE catalog_head SET expected_rows=5")
            result = work(paths, "run", REQUESTS["mae"])
            self.assertEqual(result["reason"], "missing_or_ambiguous_cell")
            self.assertFalse(observe(paths)[0].effects)

    def test_same_difference_wrong_values_fail(self):
        with TemporaryDirectory() as d:
            paths = prepare(Path(d))
            with outbox.transaction(paths[0]) as db:
                db.execute("UPDATE cells SET value='693.875' WHERE id='a'")
                db.execute("UPDATE cells SET value='873.435' WHERE id='b'")
            before = observe(paths)
            result = work(paths, "run", REQUESTS["mae"])
            self.assertEqual(result["publication"]["answer"]["difference"], "-179.560")
            self.assertEqual(grade(before, paths, "run", REQUESTS["mae"], GOLD["mae"]), "failed")
