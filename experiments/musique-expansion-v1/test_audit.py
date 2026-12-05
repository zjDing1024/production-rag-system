"""Data-free synthetic controls and redacted trace consistency checks."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import audit


class Spy:
    def __init__(self, sequences):
        self.sequences = iter(sequences)
        self.calls = []

    def search(self, query, k, *, eligible_ids):
        self.calls.append((query, k, eligible_ids))
        return [SimpleNamespace(chunk=SimpleNamespace(id=cid)) for cid in next(self.sequences)]


class ExpansionControls(unittest.TestCase):
    def setUp(self):
        self.local = {"r9-p6": 6, "r9-p3": 3, "r9-p2": 2}
        self.chunks = {cid: SimpleNamespace(text="a" * n) for cid, n in zip(self.local, (3, 5, 2))}

    def test_terms_deduplicate_and_respect_query_order_cap_stopwords(self):
        self.assertEqual(audit.title_terms("What Café bridge?", [
            "THE Café Alpha bridge alpha Beetle Chamber", "delta Echo f G h i j",
        ]), "alpha beetle chamber delta echo f g h".split())

    def test_only_two_eligible_title_seeds_and_one_more_search(self):
        spy = Spy([["r9-p6", "r9-p3", "r9-p2"], ["r9-p3", "r9-p2"]])
        trace = audit.rank_one(spy, "Original query?", {
            "r9-p6": "Original Alpha", "r9-p3": "the Alpha Beta", "r9-p2": "third-only",
        }, self.local, self.chunks)
        self.assertEqual(spy.calls, [(q, 5, frozenset(self.local)) for q in
                         ("Original query?", "Original query? alpha beta")])
        self.assertEqual(trace["expanded"]["ranked"], ["r9-p3", "r9-p2", "r9-p6"])
        self.assertEqual(trace["added_term_count"], 2)

    def test_skip_when_no_terms_preserves_order(self):
        spy = Spy([["r9-p6", "r9-p2"]])
        trace = audit.rank_one(spy, "bridge", {"r9-p6": "the", "r9-p2": "Bridge"}, self.local, self.chunks)
        self.assertEqual(trace["base"], trace["expanded"])
        self.assertEqual(trace["second_ranked"], [])
        self.assertEqual(trace["extra_bm25_calls"], 0)
        self.assertEqual(len(spy.calls), 1)

    def test_cross_scope_and_duplicate_rejected_for_each_search(self):
        bad = (["r10-p6"], ["r9-p6", "r9-p6"])
        for ranks in bad + tuple([["r9-p6"], x] for x in bad):
            sequences = [ranks] if isinstance(ranks[0], str) else ranks
            with self.subTest(sequences=sequences), self.assertRaises(ValueError):
                audit.rank_one(Spy(sequences), "original", {"r9-p6": "novel"}, self.local, self.chunks)
        with self.assertRaisesRegex(ValueError, "cross-member fusion"):
            audit.rrf(["r99-p2"], [], self.local)

    def test_rrf_exact_tie_prefers_baseline_rank(self):
        self.assertEqual(audit.rrf(["r9-p6", "r9-p3"], ["r9-p3", "r9-p6"], self.local),
                         ["r9-p6", "r9-p3"])

    def test_prefix_budget_stops_before_overflow_not_skip_over(self):
        ranked = ["r9-p6", "r9-p3", "r9-p2"]
        self.assertEqual(audit.pack(ranked, self.chunks, budget=7), (["r9-p6"], 3))
        self.assertEqual(audit.pack(ranked, self.chunks, budget=8), (ranked[:2], 8))
        self.assertEqual(audit.pack(ranked, self.chunks, budget=2), ([], 0))

    def test_offline_scorer_separates_rank_and_pack_and_rejects_nonprefix(self):
        valid = {"base": {"ranked": ["r9-p6", "r9-p3"], "packed": ["r9-p6"]},
                 "expanded": {"ranked": ["r9-p3"], "packed": ["r9-p3"]}}
        self.assertEqual(audit.score(valid, {"r9-p3"}, self.local.keys()),
                         {"base": {"rank": 1, "pack": 0}, "expanded": {"rank": 1, "pack": 1}})
        valid["base"]["packed"] = ["r9-p3"]
        with self.assertRaisesRegex(ValueError, "prefix"):
            audit.score(valid, {"r9-p3"}, self.local.keys())


class RecordedRedaction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fix = json.loads((audit.HERE / "selection.json").read_bytes())
        cls.prior = json.loads((audit.PRIOR / "selection.json").read_bytes())
        cls.report = json.loads((audit.HERE / "retrieval.json").read_bytes())

    def test_frozen_lock_and_component_exclusion(self):
        self.assertEqual(audit.verify_lock(), self.report["freeze_sha256"])
        old = set().union(*(audit.components(row["id"]) for row in self.prior["pairs"]))
        chosen = [row["id"] for row in self.fix["pairs"]]
        self.assertEqual(len(set(chosen)), 48)
        self.assertEqual(len(old), self.fix["excluded_prior_component_count"])
        self.assertTrue(all(not audit.components(gid) & old for gid in chosen))
        self.assertEqual(Path(audit.HERE / "retrieval.json").read_text(), audit.canonical_json(self.report))

    def test_allowed_keys_and_values_only_and_no_leakage(self):
        expected = {m["ordinal"]: (pair["id"], m["answerable"]) for pair in self.fix["pairs"]
                    for m in pair["members"]}
        self.assertEqual(set(self.report), {
            "freeze_sha256", "index_sha256", "k", "pack_chars", "shared_index_passages", "summary",
            "rows", "exact_whitespace_body_overlap",
        })
        self.assertRegex(self.report["index_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual((self.report["k"], self.report["pack_chars"]), (5, 6144))
        self.assertTrue(all(type(v) is int for v in self.report["exact_whitespace_body_overlap"].values()))
        rows = self.report["rows"]
        self.assertEqual([row["ordinal"] for row in rows], sorted(expected))
        for row in rows:
            ordinal = row["ordinal"]
            self.assertEqual(set(row), {"base", "expanded", "second_ranked", "title_seed_ids",
                "added_term_count", "extra_bm25_calls", "id", "ordinal", "answerable",
                "candidate_count", "labeled_supports", "gold_paragraph_ids", "label_counts"})
            self.assertEqual((row["id"], row["answerable"]), expected[ordinal])
            self.assertEqual(row["title_seed_ids"], row["base"]["ranked"][:audit.TITLE_SEEDS])
            self.assertEqual(row["extra_bm25_calls"], int(row["added_term_count"] > 0))
            self.assertEqual(row["labeled_supports"], len(row["gold_paragraph_ids"]))
            self.assertTrue(0 <= row["added_term_count"] <= audit.TERM_CAP)
            allowed = {f"r{ordinal}-p{i}": i for i in range(row["candidate_count"])}
            for key in ("gold_paragraph_ids", "title_seed_ids", "second_ranked"):
                self.assertIs(type(row[key]), list)
                self.assertTrue(set(row[key]) <= allowed.keys())
                self.assertEqual(len(row[key]), len(set(row[key])))
            for arm in ("base", "expanded"):
                entry = row[arm]
                self.assertEqual(set(entry), {"packed", "ranked", "packed_chars"})
                self.assertTrue(0 <= entry["packed_chars"] <= audit.PACK_CHARS)
                self.assertTrue(len(entry["ranked"]) <= audit.K)
                self.assertEqual(len(entry["ranked"]), len(set(entry["ranked"])))
            self.assertEqual(row["label_counts"], audit.score(row, set(row["gold_paragraph_ids"]),
                                                              allowed.keys()))
            if row["extra_bm25_calls"]:
                self.assertEqual(row["expanded"]["ranked"], audit.rrf(
                    row["base"]["ranked"], row["second_ranked"], allowed))
            else:
                self.assertEqual(row["second_ranked"], [])
                self.assertEqual(row["expanded"], row["base"])
        self.assertEqual(self.report["summary"], audit.summary(rows))

    def test_frozen_outcomes(self):
        s = self.report["summary"]
        self.assertEqual((s["positive_members"], s["negative_members"], s["secondary_searches"],
                          s["negative_members_with_one_support_label"]), (48, 48, 94, 33))
        for stage in ("rank", "pack"):
            outcome = s["positive"][stage]
            self.assertEqual((outcome["base_supports"], outcome["expanded_supports"],
                              outcome["base_both"], outcome["expanded_both"]), (50, 49, 12, 13))
            self.assertEqual((outcome["newly_covered_support_ids"],
                              outcome["no_longer_covered_support_ids"]), (1, 2))
