import json
from pathlib import Path
import runpy
import tempfile
import unittest

from rag_foundation.sqlite_paper_agent import SQLitePaperAgent

HERE = Path(__file__).resolve().parents[1] / "experiments" / "sqlite-paper-agent-v1"
REPLAY = runpy.run_path(str(HERE / "replay.py"))


class SQLitePaperAgentTests(unittest.TestCase):
    def case(self, name):
        return REPLAY["run_case"](name)["result"]

    def test_frozen_receipts(self):
        self.assertEqual(REPLAY["replay"](), json.loads((HERE / "report.json").read_text()))

    def test_positive_controls_two_revisions(self):
        for name, rev in (("stable_a", 1), ("stable_b", 2)):
            with self.subTest(name=name):
                result = self.case(name)
                self.assertEqual(result["released_revision"], rev)
                self.assertEqual(result["publication"]["answer"]["value"], "right")
                self.assertEqual(result["publication"]["citations"][0]["source"], REPLAY["TACL_URL"])
                self.assertEqual(result["attempts"][0]["renderer_calls"], 1)

    def test_entry_snapshot_is_explicitly_historical_not_latest(self):
        row = REPLAY["run_case"]("as_of")
        self.assertEqual(row["writes"][0]["committed_revision"], 2)
        out = row["result"]
        self.assertEqual(out["released_revision"], 1)
        self.assertEqual(out["attempts"][0]["pinned_head_at_end"], 1)
        self.assertIsNone(out["attempts"][0]["observed_fresh_head"])

    def test_latest_restarts_from_page_one(self):
        out = self.case("latest_restart")
        old, fresh = out["attempts"]
        self.assertEqual((old["pinned_head_at_end"], old["observed_fresh_head"]), (1, 2))
        self.assertEqual(old["renderer_calls"], 0)
        self.assertFalse(old["released"])
        self.assertEqual([p["ids"] for p in old["pages"]], [p["ids"] for p in fresh["pages"]])
        self.assertEqual([p["revision"] for p in fresh["pages"]], [2, 2])
        self.assertEqual(out["released_revision"], 2)

    def test_writer_churn_is_bounded(self):
        out = self.case("latest_churn")
        self.assertEqual(len(out["attempts"]), 2)
        self.assertEqual(out["reason"], "stale_retry_exhausted")
        self.assertIsNone(out["publication"])
        self.assertTrue(all(t["renderer_calls"] == 0 for t in out["attempts"]))

    def test_first_page_same_revision_cannot_hide_conflict(self):
        incomplete = self.case("truncated")
        conflict = self.case("conflict")
        trace, = incomplete["attempts"]
        self.assertEqual((trace["observed_rows"], trace["expected_rows"]), (2, 3))
        self.assertFalse(trace["terminal"])
        self.assertEqual(incomplete["reason"], "incomplete_catalog")
        self.assertEqual(conflict["reason"], "reviewed_value_conflict")
        for out in (incomplete, conflict):
            self.assertIsNone(out["publication"])
            self.assertEqual(out["attempts"][0]["ranking_attempts"], 0)

    def test_terminal_is_not_manifest_coverage(self):
        out = self.case("count_mismatch")
        self.assertTrue(out["attempts"][0]["terminal"])
        self.assertEqual(out["reason"], "incomplete_catalog")

    def test_changed_conflict_cannot_be_hidden_by_splicing(self):
        out = self.case("migrating_conflict")
        self.assertEqual([t["reason"] for t in out["attempts"]],
                         ["stale_snapshot", "reviewed_value_conflict"])
        self.assertIsNone(out["publication"])

    def test_catalog_revision_does_not_override_pdf_page(self):
        out = self.case("wrong_page")
        self.assertEqual(out["reason"], "citation_locator_mismatch")
        self.assertEqual(out["attempts"][0]["renderer_calls"], 0)
        self.assertIsNone(out["publication"])

    def test_missing_database_is_not_created(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "missing.db"
            out = SQLitePaperAgent(path).answer(REPLAY["REQUEST"])
            self.assertEqual(out["reason"], "catalog_unavailable_or_invalid")
            self.assertFalse(path.exists())
