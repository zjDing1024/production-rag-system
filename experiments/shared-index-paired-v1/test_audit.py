import json
import subprocess
import sys
import unittest
from unittest.mock import Mock

from audit import HERE, ROOT, check, exercise, freeze, plans
from rag_foundation.context_pair import trace_contexts
from rag_foundation.corpus import Chunk, digest
from rag_foundation.retrieval import BM25


def fixture_chunk(cid, text):
    return Chunk(cid, cid, "Fixture", text, "https://example.test/source#" + cid,
                 digest(text.encode()), "MIT", 0, len(text), 1, 1)


class SharedIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((HERE / "oracle.json").read_bytes())
        cls.plans = plans(cls.fixture)

    def test_real_corpus_index_top3_and_packed_separation(self):
        self.assertEqual((self.plans["flask_chunks"], self.plans["fixture_chunks"]), (471, 8))
        for row in self.plans["rows"]:
            self.assertEqual(row["index_chunks"], 479)
            self.assertEqual(len(row["natural"]), 3)
            self.assertTrue(row["comparison_ready"])
            self.assertTrue(all(r["in_index"] and r["in_top3"] and r["naturally_packed"]
                                for r in row["required"].values()))
            self.assertEqual(row["natural"], row["oracle"])

    def test_rank_cutoff_replaces_one_lowest_nonrequired_slot(self):
        index = BM25([fixture_chunk(cid, "term") for cid in "abcd"])
        row = trace_contexts(index, "term", ("a", "d"))
        self.assertTrue(row["comparison_ready"])
        self.assertTrue(row["required"]["d"]["in_index"])
        self.assertEqual(row["required"]["d"]["rank"], 4)
        self.assertFalse(row["required"]["d"]["in_top3"])
        self.assertEqual([p["id"] for p in row["oracle"]], ["a", "b", "d"])
        self.assertEqual(row["replaced_slots"], [{"position": 3, "removed": "c", "inserted": "d"}])

    def test_packing_loss_is_not_rank_loss_and_cannot_pad(self):
        index = BM25([fixture_chunk(cid, "term") for cid in "abcd"])
        row = trace_contexts(index, "term", ("a", "c"), char_budget=8)
        self.assertTrue(row["required"]["c"]["in_top3"])
        self.assertFalse(row["required"]["c"]["naturally_packed"])
        self.assertEqual(row["reason"], "natural_packet_not_three")
        self.assertFalse(row["comparison_ready"])
        self.assertEqual(row["oracle"], [])

    def test_oracle_over_budget_or_slack_is_not_a_paired_treatment(self):
        index = BM25([fixture_chunk(cid, "term") for cid in "abc"] +
                     [fixture_chunk("d", "other" * 30)])
        for kwargs in ({"char_budget": 12}, {"length_slack": 2}):
            rejected = trace_contexts(index, "term", ("a", "d"), **kwargs)
            self.assertFalse(rejected["comparison_ready"])
            self.assertEqual(rejected["reason"], "oracle_not_comparable")
        missing = trace_contexts(index, "term", ("a", "z"))
        self.assertEqual(missing["reason"], "required_not_indexed")

    def test_mock_dispatch_and_actual_wire_shape(self):
        client = Mock(return_value={"http_status": 503, "reason": "fixture", "body": None})
        rows = exercise(self.fixture, self.plans, client=client)
        self.assertEqual(client.call_count, 4)
        for row in rows:
            natural, oracle = (row["arms"][arm]["request"] for arm in ("natural", "oracle"))
            self.assertEqual(json.dumps(natural), json.dumps(oracle))
            user = json.loads(natural["messages"][1]["content"])
            self.assertEqual(len(user["excerpts"]), 3)
            for excerpt in user["excerpts"]:
                self.assertEqual(set(excerpt), {"id", "text"})
                self.assertEqual(len(excerpt["id"]), 8)
            self.assertNotIn("tools", natural)

    def test_cli_and_recorded_replay(self):
        named = subprocess.run([sys.executable, "-B", str(HERE / "audit.py"), "--case",
                                "python-accumulate-isqrt"], check=True, capture_output=True, cwd=ROOT)
        self.assertEqual(json.loads(named.stdout), self.plans["rows"][0])
        report = check(freeze(), self.fixture, self.plans)
        self.assertEqual(report["summary"]["natural"]["model_calls"], 2)
        self.assertEqual(report["summary"]["oracle"]["model_calls"], 2)
