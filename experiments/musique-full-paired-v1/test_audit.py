import json
from pathlib import Path
import unittest

from audit import verify_lock
from dataset import HERE, Member, overlap, paragraph_chunks, rank_member, select
from rag_foundation.scoped_pipeline import EligibleBM25
from text_pilot import assess, make_request, opaque, tally


def member(ordinal, label, parts, gid="2hop__example"):
    return Member(ordinal, {"id": gid, "answerable": label, "question": "apple fruit",
                            "paragraphs": [{"idx": idx, "paragraph_text": txt, "is_supporting": s}
                                           for idx, txt, s in parts]})


def wire(ans, citations, declared):
    return {"http_status": 200, "body": json.dumps({"choices": [{
        "finish_reason": "stop", "message": {"content": json.dumps({
            "answer": ans, "citations": citations, "answerable": declared})}}]})}


class MuSiQuePairsTests(unittest.TestCase):
    def score(self, response, *, label=False, ids=None, eligible=None):
        return assess(response, label=label, aliases=["New York"], positives={"r2-p0"},
                      reverse=ids or {"alias": "r2-p0"}, eligible=eligible or {"r2-p0"})

    def test_full_ids_preserve_distinct_ordinal_members(self):
        yes = member(1, True, [(0, "apple", True)])
        no = member(5, False, [(0, "apple", False)])
        sample = select({yes.row["id"]: [no, yes]})["pairs"][0]
        self.assertEqual(sample["members"], [{"ordinal": 5, "answerable": False},
                                             {"ordinal": 1, "answerable": True}])
        self.assertNotEqual(yes.ordered_ids(), no.ordered_ids())

    def test_rank_filter_precedes_top_k_and_pack(self):
        yes = member(2, True, [(0, "apple", True), (1, "fruit", True)])
        no = member(3, False, [(0, "apple apple fruit", False), (1, "fruit fruit", False)])
        index = EligibleBM25(paragraph_chunks(yes) + paragraph_chunks(no))
        row, packed = rank_member(index, yes)
        self.assertEqual(set(row["ranked"]), {"r2-p0", "r2-p1"})
        self.assertTrue(all(c.id.startswith("r2-") for c in packed))
        self.assertEqual(row["dataset_support_at_pack"], 2)

    def test_recurrence_is_body_match_not_role_alignment(self):
        a = member(1, True, [(0, "apple fruit", True), (1, "orange", True)])
        b = member(2, False, [(3, "apple  fruit", False)])
        c = member(3, True, [(0, "orange", True), (1, "banana", True)], "2hop__another")
        d = member(4, False, [(0, "banana", False)], "2hop__another")
        data = overlap({a.row["id"]: [a, b], c.row["id"]: [c, d]}, [a, b, c, d])
        self.assertEqual(data["positive_support_exact_present_in_negative"], 2)
        self.assertEqual(data["positive_support_exact_absent_from_negative"], 2)
        self.assertEqual(data["absent_support_exact_in_other_selected_members"], 2)

    def test_wire_only_contains_question_and_body_not_support_labels(self):
        yes = member(2, True, [(0, "apple body", True)])
        req, rev = make_request(yes.row["question"], paragraph_chunks(yes))
        self.assertEqual(json.loads(req["messages"][1]["content"]), {
            "question": "apple fruit", "excerpts": [{"id": opaque("r2-p0"), "text": "apple body"}]})
        self.assertEqual(set(rev.values()), {"r2-p0"})
        self.assertNotIn("tools", req)

    def test_false_flag_with_visible_payload_is_not_clean_withholding(self):
        clean = self.score(wire(None, [], False))
        visible = self.score(wire("New York", ["alias"], False))
        self.assertEqual(clean["status"], "withheld")
        self.assertTrue(clean["negative_clean_withheld"])
        self.assertEqual(visible["status"], "invalid_response")
        self.assertTrue(visible["negative_visible_payload"])
        self.assertTrue(visible["alias_exact"])
        self.assertFalse(visible["negative_clean_withheld"])

    def test_cross_member_citation_attempt_rejected_even_if_mapped(self):
        with_cross_id = self.score(wire("New York", ["other"], True), label=True,
                                   ids={"other": "r3-p0"})
        self.assertEqual(with_cross_id["status"], "invalid_response")
        self.assertEqual(with_cross_id["unlisted_citation_count"], 1)
        self.assertEqual(with_cross_id["accepted_citations"], [])

    def test_public_receipts_consistent_and_redacted(self):
        self.assertTrue(verify_lock())
        frozen = json.loads((HERE / "selection.json").read_bytes())
        retrieval = json.loads((HERE / "retrieval.json").read_bytes())
        cpu = json.loads((HERE / "recorded-redacted.json").read_bytes())
        self.assertEqual(cpu["index_sha256"], retrieval["index_sha256"])
        self.assertEqual(cpu["summary"], tally(cpu["rows"]))
        expected = {m["ordinal"] for p in frozen["pairs"][:2] for m in p["members"]}
        self.assertEqual(expected, {r["ordinal"] for r in cpu["rows"]})
        for row in retrieval["rows"]:
            owned = "r" + str(row["ordinal"]) + "-p"
            self.assertTrue(all(cid.startswith(owned) for cid in row["ranked"]))
            self.assertLessEqual(set(row["packed"]), set(row["ranked"]))
        for row in cpu["rows"]:
            self.assertLessEqual(set(row.get("accepted_citations", [])), set(row["packed"]))
            banned = {"question", "answer", "answer_aliases", "title", "paragraph_text", "wire",
                      "request", "body", "messages", "response"}
            self.assertFalse(set(row) & banned)

    def test_private_receipt_cannot_target_repository_or_replace_existing(self):
        import subprocess
        import sys
        import tempfile
        from audit import ROOT
        with tempfile.TemporaryDirectory() as directory:
            occupied = Path(directory) / "owned.txt"
            occupied.write_text("unchanged")
            for target in (ROOT / "must-not-create.json", occupied):
                run = subprocess.run([sys.executable, "-B", str(HERE / "audit.py"),
                                      "--dataset", "/nonexistent", "--assets", "/nonexistent",
                                      "--private-receipt", str(target)],
                                     capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(run.returncode, 2)
                self.assertIn("new path outside the project", run.stderr)
            self.assertEqual(occupied.read_text(), "unchanged")
