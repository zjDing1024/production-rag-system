"""Measure evidence availability across one shared BM25 index and two packs."""
from .provenance_pipeline import render_provenance
from .retrieval import BM25


def trace_contexts(index, question, required, *, char_budget=900, length_slack=180):
    if not isinstance(index, BM25) or len(required) != 2 or len(set(required)) != 2:
        raise ValueError("one index and two distinct reviewed IDs are required")
    chunks = {c.id: c for c in index.chunks}
    hits = index.search(question, len(chunks))
    positions = {hit.chunk.id: ordinal for ordinal, hit in enumerate(hits, 1)}
    ranked = [hit.chunk.id for hit in hits[:3]]
    natural = []
    for cid in ranked:
        cost = sum(len(chunks[i].text) for i in natural) + len(chunks[cid].text)
        if cost > char_budget:
            break
        natural.append(cid)
    trace = {
        "index_chunks": len(chunks), "lexical_hits": len(hits),
        "natural_ranked_top3": ranked,
        "natural_scores": {h.chunk.id: h.score for h in hits[:3]},
        "required": {cid: {"in_index": cid in chunks, "rank": positions.get(cid),
                           "in_top3": cid in ranked, "naturally_packed": cid in natural}
                     for cid in required},
        "comparison_ready": False, "reason": None, "natural": [], "oracle": [],
        "replaced_slots": [], "natural_chars": 0, "oracle_chars": 0,
    }

    def packet(cid):
        return {"id": cid, "text": chunks[cid].text, "source": render_provenance(chunks[cid])["locator"]}

    trace["natural"] = [packet(cid) for cid in natural]
    trace["natural_chars"] = sum(len(row["text"]) for row in trace["natural"])
    if not set(required) <= set(chunks):
        return {**trace, "reason": "required_not_indexed"}
    if len(natural) != 3:
        return {**trace, "reason": "natural_packet_not_three"}
    oracle = list(natural)
    # Exactly replace the lowest natural distractor slots needed to provide both
    # reviewed passages; leave matching IDs and unchanged positions untouched.
    for cid in required:
        if cid in oracle:
            continue
        slot = next(i for i in (2, 1, 0) if oracle[i] not in required)
        trace["replaced_slots"].append({"position": slot + 1, "removed": oracle[slot], "inserted": cid})
        oracle[slot] = cid
    trace["oracle"] = [packet(cid) for cid in oracle]
    trace["oracle_chars"] = sum(len(row["text"]) for row in trace["oracle"])
    if trace["oracle_chars"] > char_budget or abs(trace["oracle_chars"] - trace["natural_chars"]) > length_slack:
        return {**trace, "reason": "oracle_not_comparable"}
    return {**trace, "comparison_ready": True, "reason": "matched_slot_budget"}
