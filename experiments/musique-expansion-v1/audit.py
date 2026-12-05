"""Deterministic title expansion over the pinned MuSiQue Full dev candidates."""
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIOR = ROOT / "experiments/musique-full-paired-v1"
sys.path[:0] = [str(PRIOR), str(ROOT / "src")]

from dataset import (EXPECTED_SHA256, K, PACK_CHARS, file_sha, inspect_paragraphs,
                     load, normalize_paragraph, paragraph_chunks, select as prior_selection)
from rag_foundation.corpus import canonical_json
from rag_foundation.retrieval import tokenize
from rag_foundation.scoped_pipeline import EligibleBM25, chunks_fingerprint

SALT = "portfolio-musique-expansion-2hop-v1:"
N_PAIRS = 48
TITLE_SEEDS = 2
TERM_CAP = 8
RRF_CONSTANT = 60
STOP = frozenset("""
a an and are as at be been being by did do does for from had has have how in into
is it its of on or that the their them they this to was were what when where which
who whom whose why will with you your
""".split())
LOCKED = ("audit.py", "PROTOCOL.md", "selection.json",
          "../musique-full-paired-v1/dataset.py", "../musique-full-paired-v1/selection.json",
          "../../src/rag_foundation/corpus.py", "../../src/rag_foundation/retrieval.py",
          "../../src/rag_foundation/scoped_pipeline.py")


def components(gid):
    match = re.fullmatch(r"2hop__(\d+)_(\d+)", gid)
    if not match or len(set(match.groups())) != 2:
        raise ValueError("invalid two-hop group ID")
    return frozenset(match.groups())


def select(groups, previous):
    if prior_selection(groups) != previous:
        raise ValueError("prior frozen selection does not match pinned dataset")
    excluded = set().union(*(components(item["id"]) for item in previous["pairs"]))
    candidates = [gid for gid in groups if gid.startswith("2hop__")
                  and not components(gid) & excluded]
    chosen = sorted(candidates, key=lambda gid: (
        hashlib.sha256((SALT + gid).encode("ascii")).hexdigest(), gid
    ))[:N_PAIRS]
    if len(chosen) != N_PAIRS:
        raise ValueError("not enough component-disjoint candidates")
    counts = Counter(c for gid in chosen for c in components(gid))
    return {
        "dataset_sha256": EXPECTED_SHA256,
        "prior_selection_sha256": file_sha(PRIOR / "selection.json"),
        "salt": SALT,
        "excluded_prior_component_count": len(excluded),
        "twohop_eligible_after_prior_component_exclusion": len(candidates),
        "old_new_component_overlap": len(set(counts) & excluded),
        "new_distinct_components": len(counts),
        "new_repeated_component_count": sum(n > 1 for n in counts.values()),
        "new_pairs_using_a_repeated_component": sum(
            any(counts[c] > 1 for c in components(gid)) for gid in chosen
        ),
        "pairs": [{"id": gid, "members": [
            {"ordinal": m.ordinal, "answerable": m.row["answerable"]} for m in groups[gid]
        ]} for gid in chosen],
    }


def title_terms(query, titles):
    """Use only ordered titles of eligible top hits; never gold or other rows."""
    seen = set(tokenize(query)) | STOP
    terms = []
    for title in titles:
        for term in tokenize(title):
            if term in seen:
                continue
            seen.add(term)
            terms.append(term)
            if len(terms) == TERM_CAP:
                return terms
    return terms


def rrf(first, second, local_ordinals):
    ranks = [{cid: i for i, cid in enumerate(order, 1)} for order in (first, second)]
    if any(len(r) != len(order) for r, order in zip(ranks, (first, second))):
        raise ValueError("duplicate within rank")
    ids = ranks[0].keys() | ranks[1].keys()
    if not ids <= local_ordinals.keys():
        raise ValueError("cross-member fusion")
    scores = {cid: sum(Fraction(1, RRF_CONSTANT + rank[cid]) for rank in ranks if cid in rank)
              for cid in ids}
    return sorted(ids, key=lambda cid: (-scores[cid], ranks[0].get(cid, K + 1),
                                       local_ordinals[cid]))[:K]


def pack(ranked, chunks, budget=PACK_CHARS):
    packed, size = [], 0
    for cid in ranked:
        n = len(chunks[cid].text)
        if size + n > budget:
            break
        packed.append(cid)
        size += n
    return packed, size


def rank_one(index, query, titles, local_ordinals, chunks):
    """No role labels accepted. The candidate whitelist remains fixed."""
    allowed = frozenset(local_ordinals)
    def search(q):
        ids = [hit.chunk.id for hit in index.search(q, K, eligible_ids=allowed)]
        if len(ids) > K or len(set(ids)) != len(ids) or not set(ids) <= allowed:
            raise ValueError("invalid or cross-member search result")
        return ids

    base = search(query)
    seeds = base[:TITLE_SEEDS]
    terms = title_terms(query, [titles[cid] for cid in seeds])
    second = search(query + " " + " ".join(terms)) if terms else []
    expanded = rrf(base, second, local_ordinals) if terms else base[:]
    def arm(ranked):
        packed, size = pack(ranked, chunks)
        return {"ranked": ranked, "packed": packed, "packed_chars": size}
    return {"base": arm(base), "expanded": arm(expanded), "second_ranked": second,
            "title_seed_ids": seeds, "added_term_count": len(terms),
            "extra_bm25_calls": int(bool(terms))}


def score(traces, supports, whitelist):
    """A separate offline label scorer; never given to retrieval."""
    result = {}
    for arm in ("base", "expanded"):
        ranked, packed = traces[arm]["ranked"], traces[arm]["packed"]
        if packed != ranked[:len(packed)] or not set(ranked) <= whitelist:
            raise ValueError("pack is not a member-local rank prefix")
        result[arm] = {"rank": len(supports.intersection(ranked)),
                       "pack": len(supports.intersection(packed))}
    return result


def summary(rows):
    pos = [row for row in rows if row["answerable"]]
    neg = [row for row in rows if not row["answerable"]]
    result = {
        "selected_members": len(rows),
        "positive_members": len(pos),
        "negative_members": len(neg),
        "positive_support_total": sum(row["labeled_supports"] for row in pos),
        "secondary_searches": sum(row["extra_bm25_calls"] for row in rows),
        "base_arm_bm25_calls": len(rows),
        "expanded_arm_bm25_calls_if_run_alone": len(rows) + sum(
            row["extra_bm25_calls"] for row in rows
        ),
        "cross_member_rank_pack_or_seed_events": 0,
        "model_calls": 0,
        "positive": {},
        "negative_support_labels": sum(row["labeled_supports"] for row in neg),
        "negative_members_with_one_support_label": sum(row["labeled_supports"] == 1 for row in neg),
        "negative_members_with_different_final_rank": sum(
            row["base"]["ranked"] != row["expanded"]["ranked"] for row in neg
        ),
        "negative_members_with_different_final_pack": sum(
            row["base"]["packed"] != row["expanded"]["packed"] for row in neg
        ),
    }
    for stage, order_key in (("rank", "ranked"), ("pack", "packed")):
        transitions = {f"{a}->{b}": 0 for a in range(3) for b in range(3)}
        gains = losses = 0
        for row in pos:
            a, b = (row["label_counts"][arm][stage] for arm in ("base", "expanded"))
            transitions[f"{a}->{b}"] += 1
            support = set(row["gold_paragraph_ids"])
            before = support.intersection(row["base"][order_key])
            after = support.intersection(row["expanded"][order_key])
            gains += len(after - before)
            losses += len(before - after)
        result["positive"][stage] = {
            "transitions": transitions,
            "members_gain_count": sum(v for k, v in transitions.items() if k[0] < k[-1]),
            "members_loss_count": sum(v for k, v in transitions.items() if k[0] > k[-1]),
            "newly_covered_support_ids": gains, "no_longer_covered_support_ids": losses,
            "base_supports": sum(row["label_counts"]["base"][stage] for row in pos),
            "expanded_supports": sum(row["label_counts"]["expanded"][stage] for row in pos),
            "base_both": sum(row["label_counts"]["base"][stage] == 2 for row in pos),
            "expanded_both": sum(row["label_counts"]["expanded"][stage] == 2 for row in pos),
        }
    return result


def gold_texts(members):
    return [normalize_paragraph(p["paragraph_text"])
            for m in members if m.row["answerable"] for p in inspect_paragraphs(m)
            if p["is_supporting"]]


def exact_overlap(current_members, old_members, groups, selected):
    old_gold = set(gold_texts(old_members))
    new_gold = gold_texts(current_members)
    old_pool = {normalize_paragraph(p["paragraph_text"]) for m in old_members
                for p in inspect_paragraphs(m)}
    others = {m.ordinal: {normalize_paragraph(p["paragraph_text"]) for p in inspect_paragraphs(m)}
              for m in current_members}
    novel_member_occurrences = Counter(body for bodies in others.values() for body in bodies)
    absent = retained = in_other = 0
    for pair in selected["pairs"]:
        pos, neg = sorted(groups[pair["id"]], key=lambda m: not m.row["answerable"])
        for body in gold_texts([pos]):
            if body in others[neg.ordinal]:
                retained += 1
            else:
                absent += 1
                in_other += novel_member_occurrences[body] > 1
    return {
        "new_positive_support_occurrences": len(new_gold),
        "distinct_new_positive_support_bodies": len(set(new_gold)),
        "new_positive_support_occurrences_matching_prior_positive_support": sum(
            b in old_gold for b in new_gold
        ),
        "new_positive_support_occurrences_matching_any_prior_candidate": sum(
            b in old_pool for b in new_gold
        ),
        "new_positive_support_occurrences_retained_in_own_negative": retained,
        "new_positive_support_occurrences_absent_from_own_negative": absent,
        "absent_support_occurrences_recurring_in_other_new_members": in_other,
    }


def report(groups, fixed, previous, lock_sha):
    if select(groups, previous) != fixed:
        raise ValueError("frozen IDs or ordinals changed")
    members = sorted((m for pair in fixed["pairs"] for m in groups[pair["id"]]),
                     key=lambda m: m.ordinal)
    chunks = [chunk for m in members for chunk in paragraph_chunks(m)]
    index = EligibleBM25(chunks)
    by_id = {chunk.id: chunk for chunk in chunks}
    rows = []
    for m in members:
        para = inspect_paragraphs(m)
        if any(type(p["title"]) is not str for p in para):
            raise ValueError("expected original paragraph titles")
        local = {m.namespaced(p["idx"]): p["idx"] for p in para}
        trace = rank_one(index, m.row["question"], {m.namespaced(p["idx"]): p["title"] for p in para},
                         local, by_id)
        supports = {m.namespaced(p["idx"]) for p in para if p["is_supporting"]}
        if len(supports) not in ({2} if m.row["answerable"] else {0, 1}):
            raise ValueError("unexpected original support labels")
        rows.append({"ordinal": m.ordinal, "id": m.row["id"], "answerable": m.row["answerable"],
                     "candidate_count": len(local), "labeled_supports": len(supports),
                     "gold_paragraph_ids": sorted(supports), **trace,
                     "label_counts": score(trace, supports, local.keys())})
    return {"freeze_sha256": lock_sha, "index_sha256": chunks_fingerprint(chunks),
            "k": K, "pack_chars": PACK_CHARS, "shared_index_passages": len(chunks),
            "summary": summary(rows), "rows": rows, "exact_whitespace_body_overlap": exact_overlap(
                members, [m for item in previous["pairs"] for m in groups[item["id"]]],
                groups, fixed)}


def verify_lock():
    lock = HERE / "protocol.lock.json"
    expected = {path: file_sha(HERE / path) for path in LOCKED}
    if json.loads(lock.read_bytes()) != expected:
        raise ValueError("frozen protocol files changed")
    return file_sha(lock)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dataset", type=Path, required=True)
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--select", action="store_true")
    modes.add_argument("--plan", action="store_true")
    modes.add_argument("--check", action="store_true")
    args = cli.parse_args()
    groups = load(args.dataset)
    previous = json.loads((PRIOR / "selection.json").read_bytes())
    if args.select:
        print(canonical_json(select(groups, previous)), end="")
        return
    lock = verify_lock()
    fixed = json.loads((HERE / "selection.json").read_bytes())
    rendered = canonical_json(report(groups, fixed, previous, lock))
    if args.check:
        if rendered.encode() != (HERE / "retrieval.json").read_bytes():
            raise ValueError("recorded retrieval differs from exact replay")
        print("Frozen MuSiQue title expansion trace matches.")
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
