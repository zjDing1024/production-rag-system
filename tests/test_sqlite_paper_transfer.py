import json
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parents[1] / "experiments" / "sqlite-paper-transfer-v1"
REPLAY = runpy.run_path(str(HERE / "replay.py"))


class SQLitePaperTransferTests(unittest.TestCase):
    def case(self, name):
        return REPLAY["run_case"](name)["result"]

    def test_frozen_replay(self):
        self.assertEqual(REPLAY["replay"](), json.loads((HERE / "report.json").read_text()))

    def test_numeric_unit_and_split(self):
        formal = self.case("formal_standard")["publication"]["answer"]
        self.assertEqual(formal, {"value": 568, "unit": "em_percentage_point_tenths",
                                  "value_type": "integer"})
        self.assertEqual(self.case("formal_wiki")["publication"]["answer"]["value"], 680)
        self.assertEqual(self.case("old_standard")["publication"]["answer"]["value"], 561)

    def test_same_number_other_edition_not_substitute(self):
        self.assertEqual(self.case("only_v4")["attempts"][0]["ranking_attempts"], 0)
        self.assertIsNone(self.case("relabeled_v4")["publication"])
        self.assertEqual(self.case("relabeled_v4")["attempts"][0]["renderer_calls"], 0)

    def test_missing_or_wrong_split_stops(self):
        self.assertEqual(self.case("missing_split")["reason"], "clarify_split")
        self.assertEqual(self.case("missing_split")["attempts"][0]["retrieval_attempts"], 0)
        self.assertIsNone(self.case("only_wiki")["publication"])

    def test_late_write_discards_render_and_restarts_whole_scan(self):
        out = self.case("late_recovery")
        stale, retry = out["attempts"]
        self.assertEqual((stale["before_candidate_head"], stale["after_candidate_head"]), (1, 2))
        self.assertEqual((stale["renderer_calls"], stale["released"]), (1, False))
        self.assertEqual([p["ids"] for p in stale["pages"]], [p["ids"] for p in retry["pages"]])
        self.assertEqual([p["revision"] for p in retry["pages"]], [2, 2])
        self.assertEqual(out["released_revision"], 2)

    def test_removed_evidence_after_render_cannot_release(self):
        out = self.case("late_removal")
        self.assertIsNone(out["publication"])
        self.assertEqual([a["renderer_calls"] for a in out["attempts"]], [1, 0])

    def test_repeated_late_writes_exhaust_retry(self):
        out = self.case("late_churn")
        self.assertEqual([(a["before_candidate_head"], a["after_candidate_head"], a["renderer_calls"],
                           a["released"]) for a in out["attempts"]], [(1, 2, 1, False), (2, 3, 1, False)])
        self.assertIsNone(out["publication"])
