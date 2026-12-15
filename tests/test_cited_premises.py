import unittest

from rag_foundation.cited_premises import check_coverage


class CitedPremisesTest(unittest.TestCase):
    groups = {"entity": ["S1", "S3"], "locale": ["S2"]}

    def test_alternative_citations_preserved(self):
        self.assertEqual(check_coverage(self.groups, ["S1", "S2", "S3"], ["S3", "S2"]).decision, "covered")

    def test_packed_vs_cited_gap(self):
        a = check_coverage(self.groups, ["S1", "S4", "S2"], ["S1", "S4"])
        self.assertEqual((a.decision, a.missing_from_pack, a.missing_from_citations),
                         ("missing_cited_premise", (), ("locale",)))
        b = check_coverage(self.groups, ["S1", "S4"], ["S1", "S4"])
        self.assertEqual((b.decision, b.missing_from_pack), ("missing_packed_premise", ("locale",)))

    def test_extra_is_visible_without_erasing_coverage(self):
        a = check_coverage(self.groups, ["S1", "S2", "S4"], ["S4", "S2", "S1"])
        self.assertEqual((a.decision, a.unreviewed_citations), ("covered", ("S4",)))

    def test_known_insufficiency_not_reported_as_model_refusal(self):
        a = check_coverage(self.groups, ["S1", "S2"], ["S1", "S2"], reviewed_insufficient=True)
        self.assertEqual(a.decision, "reviewed_insufficient")

    def test_reject_duplicated_empty_or_unknown_citations(self):
        for cited in ([], ["S1", "S1"], ["S1", "S2", "S4"], "S1", [" S1"], [2]):
            with self.subTest(cited=cited):
                self.assertEqual(check_coverage(self.groups, ["S1", "S2"], cited).decision, "invalid_citations")

    def test_invalid_review_inputs_cannot_create_vacuous_pass(self):
        for groups, pack in (({}, ["S1"]), ({"entity": []}, ["S1"]),
                             ({"entity": ["S1", "S1"]}, ["S1"]),
                             ({"entity": "S1"}, ["S1"]), (self.groups, ["S1", "S1"])):
            with self.subTest(groups=groups, pack=pack), self.assertRaises(ValueError):
                check_coverage(groups, pack, ["S1"])

    def test_transparent_to_pack_and_citation_order(self):
        a = check_coverage(self.groups, ["S1", "S2", "S4"], ["S1", "S2"])
        b = check_coverage(self.groups, ["S4", "S2", "S1"], ["S2", "S1"])
        self.assertEqual(a, b)

    def test_historical_and_authored_golden_replay(self):
        import subprocess
        import sys
        from pathlib import Path
        replay = Path(__file__).resolve().parents[1] / "experiments/cited-premises-v1/replay.py"
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(replay), "--check"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        self.assertIn("12 historical receipts and seven authored controls match", result.stdout)
