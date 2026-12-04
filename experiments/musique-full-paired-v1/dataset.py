"""Original MuSiQue Full paired sampling and no-text retrieval receipts."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rag_foundation.corpus import Chunk, digest
from rag_foundation.scoped_pipeline import EligibleBM25, chunks_fingerprint

EXPECTED_BYTES = 59_422_562
EXPECTED_SHA256 = "8cab31d56a3a1c4ef491b205a8dab3f1ac9c66e472098c6cf1de4e20294f7a4a"
SELECT = "portfolio-musique-full-2hop-v1:"
K = 5
PACK_CHARS = 6144


@dataclass(frozen=True)
class Member:
    ordinal: int
    row: dict

    def namespaced(self, idx):
        return f"r{self.ordinal}-p{idx}"

    def ordered_ids(self):
        return [self.namespaced(p["idx"]) for p in self.row["paragraphs"]]


def file_sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1 << 20), b""):
            h.update(data)
    return h.hexdigest()


def load(path):
    if path.stat().st_size != EXPECTED_BYTES or file_sha(path) != EXPECTED_SHA256:
        raise ValueError("expected the exact pinned Full v1.0 dev JSONL")
    groups = defaultdict(list)
    with path.open(encoding="utf-8") as source:
        for ordinal, line in enumerate(source, 1):
            row = json.loads(line)
            groups[row["id"]].append(Member(ordinal, row))
    for pair in groups.values():
        if (len(pair) != 2 or any(type(m.row["answerable"]) is not bool for m in pair)
                or {m.row["answerable"] for m in pair} != {True, False}
                or pair[0].row["question"] != pair[1].row["question"]):
            raise ValueError("Full member alignment changed")
    return dict(groups)


def select(groups):
    eligible = [gid for gid in groups if gid.startswith("2hop__")]
    chosen = sorted(eligible, key=lambda gid: (digest((SELECT + gid).encode()), gid))[:12]
    return {"dataset_sha256": EXPECTED_SHA256, "dataset_size_bytes": EXPECTED_BYTES,
            "groups_total": len(groups), "two_hop_groups": len(eligible),
            "pairs": [{"id": gid, "members": [{"ordinal": m.ordinal, "answerable": m.row["answerable"]}
                                               for m in groups[gid]]} for gid in chosen],
            "pilot_pairs": chosen[:2]}


def chosen_members(groups, frozen):
    if select(groups) != frozen:
        raise ValueError("locked ID/ordinal/label selection changed")
    return sorted([m for item in frozen["pairs"] for m in groups[item["id"]]], key=lambda m: m.ordinal)


def inspect_paragraphs(member):
    paragraphs = member.row["paragraphs"]
    ids = [p["idx"] for p in paragraphs]
    if (len(ids) != len(set(ids)) or any(type(i) is not int or i < 0 for i in ids)
            or any(type(p["paragraph_text"]) is not str or not p["paragraph_text"].strip()
                   or type(p["is_supporting"]) is not bool for p in paragraphs)):
        raise ValueError("invalid original paragraph IDs or labels")
    return paragraphs


def paragraph_chunks(member):
    # Original candidate bodies only, not tag, answer, aliases, question
    # decomposition, or other member data. Source indexing and wire use the same text.
    return [Chunk(member.namespaced(p["idx"]), str(member.ordinal), "", p["paragraph_text"],
                  f"urn:musique:row:{member.ordinal}:paragraph:{p['idx']}",
                  digest(p["paragraph_text"].encode()), "CC-BY-4.0",
                  0, len(p["paragraph_text"]), 1, p["paragraph_text"].count("\n") + 1)
            for p in inspect_paragraphs(member)]


def normalize_paragraph(text):
    return " ".join(text.split())


def overlap(groups, members):
    """Count exact recurrence only; no paraphrases or semantic judgments."""
    by_id = defaultdict(set)
    for m in members:
        for p in inspect_paragraphs(m):
            by_id[normalize_paragraph(p["paragraph_text"])].add(m.ordinal)
    retained = removed = other = 0
    pairs = []
    for gid in dict.fromkeys(m.row["id"] for m in members):
        positive = next(m for m in groups[gid] if m.row["answerable"])
        negative = next(m for m in groups[gid] if not m.row["answerable"])
        partial = {normalize_paragraph(p["paragraph_text"]) for p in inspect_paragraphs(negative)}
        actions = []
        for p in inspect_paragraphs(positive):
            if not p["is_supporting"]:
                continue
            ntext = normalize_paragraph(p["paragraph_text"])
            keep = ntext in partial
            elsewhere = bool(by_id[ntext] - {positive.ordinal, negative.ordinal}) if not keep else False
            retained += int(keep)
            removed += int(not keep)
            other += int(elsewhere)
            actions.append({"positive_paragraph_idx": p["idx"], "in_negative_exact": keep,
                            "if_absent_reappears_in_other_selected_member_exact": elsewhere})
        if len(actions) != 2:
            raise ValueError("expected two labeled supports on each complete member")
        pairs.append({"id": gid, "supports": actions})
    return {"positive_support_exact_present_in_negative": retained,
            "positive_support_exact_absent_from_negative": removed,
            "absent_support_exact_in_other_selected_members": other, "pairs": pairs}


def rank_member(index, member):
    whitelist = frozenset(member.ordered_ids())
    query = member.row["question"]
    hit_objects = index.search(query, K, eligible_ids=whitelist)
    ranked = [h.chunk.id for h in hit_objects]
    if not set(ranked) <= whitelist:
        raise ValueError("cross-member rank leakage")
    packed, cost = [], 0
    for h in hit_objects:
        chunk = h.chunk
        if cost + len(chunk.text) > PACK_CHARS:
            break  # whole passages only, same cap for both members
        packed.append(chunk)
        cost += len(chunk.text)
    ids = [c.id for c in packed]
    if not set(ids) <= set(ranked) <= whitelist:
        raise ValueError("cross-member packing leakage")
    supporting = [member.namespaced(p["idx"]) for p in inspect_paragraphs(member) if p["is_supporting"]]
    labels = {k: sum(cid in v for cid in supporting) for k, v in (("ranked", ranked), ("packed", ids))}
    trace = {"id": member.row["id"], "ordinal": member.ordinal, "answerable": member.row["answerable"],
             "candidates": len(whitelist), "ranked": ranked, "packed": ids,
             "packed_chars": cost, "dataset_support_count": len(supporting),
             "dataset_support_at_rank": labels["ranked"], "dataset_support_at_pack": labels["packed"]}
    return trace, packed


def plans(groups, frozen):
    members = chosen_members(groups, frozen)
    chunks = [c for m in members for c in paragraph_chunks(m)]
    index = EligibleBM25(chunks)
    traces, packs = [], {}
    for m in members:
        trace, packed = rank_member(index, m)
        traces.append(trace)
        packs[m.ordinal] = packed
    pos = [row for row in traces if row["answerable"]]
    summary = {"selected_members": len(members), "shared_index_passages": len(chunks),
               "positive_gold_support_total": sum(row["dataset_support_count"] for row in pos),
               "positive_gold_support_ranked": sum(row["dataset_support_at_rank"] for row in pos),
               "positive_gold_support_packed": sum(row["dataset_support_at_pack"] for row in pos),
               "positive_members_both_ranked": sum(row["dataset_support_at_rank"] == 2 for row in pos),
               "positive_members_both_packed": sum(row["dataset_support_at_pack"] == 2 for row in pos),
               "cross_member_rank_or_pack_events": 0}
    return {"index_sha256": chunks_fingerprint(chunks), "k": K, "pack_chars": PACK_CHARS,
            "summary": summary, "rows": traces, "recurrence": overlap(groups, members)}, packs, members
