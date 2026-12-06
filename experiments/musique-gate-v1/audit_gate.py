"""Replay the frozen, label-blind MuSiQue retrieval budget comparison."""
import argparse
from collections import Counter
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent / "musique-expansion-v1"
spec = spec_from_file_location("musique_title_expansion", EXP / "audit.py")
exp = module_from_spec(spec)
spec.loader.exec_module(exp)

SALT = "musique-gate-v1:"
LOCKED = ("audit_gate.py", "PROTOCOL.md", "../musique-expansion-v1/protocol.lock.json",
          "../musique-expansion-v1/selection.json", "../musique-full-paired-v1/selection.json")


def digest(salt, key):
    return hashlib.sha256((salt + str(key)).encode("ascii")).digest()


def population(groups, old):
    exclude = set().union(*(exp.components(p["id"]) for p in old))
    picked, used = [], set(exclude)
    eligible = [g for g in groups if g.startswith("2hop__") and not exp.components(g) & exclude]
    for group in sorted(eligible, key=lambda g: (digest(SALT, g), g)):
        components = exp.components(group)
        if components & used:
            continue
        used.update(components)
        picked.append(group)
        if len(picked) == 48:
            break
    if len(picked) != 48:
        raise ValueError("fresh sample too small")
    return {"eligible_groups": len(eligible), "excluded_components": len(exclude),
            "selected_groups": picked, "component_count": len(used - exclude)}


def open_gate(scores, terms):
    return bool(terms) and (len(scores) < 2 or scores[1] * 2 <= scores[0])


def get_first(index, query, titles, allowed):
    hits = index.search(query, exp.K, eligible_ids=allowed)
    ranked = [hit.chunk.id for hit in hits]
    if len(ranked) > exp.K or len(ranked) != len(set(ranked)) or not set(ranked) <= allowed:
        raise ValueError("invalid first-pass ordering")
    scores = [h.score for h in hits]
    terms = exp.title_terms(query, [titles[c] for c in ranked[:exp.TITLE_SEEDS]])
    return ranked, scores, terms, open_gate(scores, terms)


def hash_budget(eligible, budget, replicate):
    return set(sorted(eligible, key=lambda x: (digest(f"{SALT}control:{replicate}:", x), x))[:budget])


def stats(rows, selected):
    counters = Counter({k: 0 for k in ("both", "any", "support", "gains", "losses",
                                        "union_support", "fused_support", "negative_pack_changes")})
    for r in rows:
        use = r["ordinal"] in selected
        base = set(r["base_pack"])
        pack = r["fused_pack"] if use else r["base_pack"]
        rank = r["fused"] if use else r["base"]
        union = set(r["base"]) | (set(r["second"]) if use else set())
        if not r["positive"]:
            counters["negative_pack_changes"] += pack != r["base_pack"]
            continue
        gold = set(r["gold"])
        p = gold.intersection(pack)
        before = gold & base
        counters["both"] += len(p) == 2
        counters["any"] += bool(p)
        counters["support"] += len(p)
        counters["gains"] += len(p - before)
        counters["losses"] += len(before - p)
        counters["union_support"] += len(gold & union)
        counters["fused_support"] += len(gold.intersection(rank))
    return {"extra": len(selected), "logical_queries": len(rows) + len(selected), **counters}


def run(groups, old, selection, lock):
    members = sorted((m for group in selection["selected_groups"] for m in groups[group]),
                     key=lambda m: m.ordinal)
    chunks = [c for m in members for c in exp.paragraph_chunks(m)]
    index = exp.EligibleBM25(chunks)
    lookup = {c.id: c for c in chunks}
    rows = []
    for m in members:
        para = exp.inspect_paragraphs(m)
        local = {m.namespaced(p["idx"]): p["idx"] for p in para}
        allowed = frozenset(local)
        titles = {m.namespaced(p["idx"]): p["title"] for p in para}
        q = m.row["question"]
        base, scores, terms, gated = get_first(index, q, titles, allowed)
        second = [h.chunk.id for h in index.search(q + " " + " ".join(terms), exp.K,
                                                   eligible_ids=allowed)] if terms else []
        fused = exp.rrf(base, second, local) if terms else base
        base_pack, _ = exp.pack(base, lookup)
        fused_pack, _ = exp.pack(fused, lookup)
        gold = sorted(p["idx"] for p in para if p["is_supporting"])
        positive = m.row["answerable"]
        if len(gold) not in ({2} if positive else {0, 1}):
            raise ValueError("unexpected number of gold labels")
        row = dict(ordinal=m.ordinal, positive=positive, gold=gold,
                   eligible=bool(terms), gate=gated,
                   first_two_scores=[score.hex() for score in scores[:2]])
        for k, order in dict(base=base, second=second, fused=fused,
                             base_pack=base_pack, fused_pack=fused_pack).items():
            row[k] = [local[c] for c in order]
        rows.append(row)
    eligible = {r["ordinal"] for r in rows if r["eligible"]}
    gate = {r["ordinal"] for r in rows if r["gate"]}
    subsets = {"baseline": set(), "eligible_expansion": eligible, "gate": gate}
    subsets.update({f"hash_{i}": hash_budget(eligible, len(gate), i) for i in range(8)})
    overlap = exp.exact_overlap(
        members, [m for item in old for m in groups[item["id"]]], groups,
        {"pairs": [{"id": g} for g in selection["selected_groups"]]})
    return {"protocol_sha256": lock, "dataset_sha256": exp.EXPECTED_SHA256,
            "selection": selection, "index_sha256": exp.chunks_fingerprint(chunks),
            "audit_queries": len(rows) + len(eligible), "model_calls": 0,
            "summary": {name: stats(rows, subset) for name, subset in subsets.items()},
            "hash_choices": {name: sorted(s) for name,s in subsets.items() if name.startswith("hash_")},
            "exact_body_overlap": overlap, "rows": rows}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, required=True)
    action = p.add_mutually_exclusive_group(required=True)
    for name in ("select", "record", "check"):
        action.add_argument("--" + name, action="store_true")
    args = p.parse_args()
    exp.verify_lock()
    old = [p for path in (exp.PRIOR / "selection.json", EXP / "selection.json")
           for p in json.loads(path.read_bytes())["pairs"]]
    groups = exp.load(args.dataset)
    selection = population(groups, old)
    if args.select:
        print(exp.canonical_json(selection), end="")
        return
    lock = HERE / "lock.json"
    expected = {path: exp.file_sha(HERE / path) for path in LOCKED + ("selection.json",)}
    if expected != json.loads(lock.read_bytes()) or selection != json.loads(
            (HERE / "selection.json").read_bytes()):
        raise ValueError("protocol or frozen selection changed")
    report = exp.canonical_json(run(groups, old, selection, exp.file_sha(lock)))
    if args.check:
        if report.encode() != (HERE / "receipt.json").read_bytes():
            raise ValueError("replay mismatch")
        print("Frozen gate comparison matches")
    else:
        print(report, end="")


if __name__ == "__main__":
    main()
