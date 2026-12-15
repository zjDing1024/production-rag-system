"""Offline coverage check over trusted, externally reviewed citation IDs.

Every premise needs at least one of its alternative sources. This is not a
text verifier: upstream must bind each ID to the reviewed immutable content.
"""
from dataclasses import dataclass
from typing import Mapping, Sequence


def _ids(values: Sequence[str], field: str) -> frozenset[str]:
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError(f"{field} must be a sequence")
    if any(type(item) is not str or not item or item.strip() != item for item in values):
        raise ValueError(f"{field} contains an invalid ID")
    unique = frozenset(values)
    if len(values) != len(unique):
        raise ValueError(f"{field} contains duplicate IDs")
    return unique


@dataclass(frozen=True)
class Coverage:
    decision: str
    missing_from_pack: tuple[str, ...]
    missing_from_citations: tuple[str, ...]
    unreviewed_citations: tuple[str, ...]


def check_coverage(
    required: Mapping[str, Sequence[str]], packed: Sequence[str], cited: Sequence[str],
    *, reviewed_insufficient: bool = False,
) -> Coverage:
    """Required names map to interchangeable *individually* sufficient IDs."""
    pack = _ids(packed, "packed")
    if type(reviewed_insufficient) is not bool or not required or not isinstance(required, Mapping):
        raise ValueError("a nonempty reviewed premise map is required")
    _ids(tuple(required), "premise names")
    groups = {name: _ids(ids, name) for name, ids in required.items()}
    if any(not ids for ids in groups.values()):
        raise ValueError("each premise needs at least one reviewed citation")
    gap = tuple(sorted(name for name, ids in groups.items() if not ids & pack))
    try:
        citations = _ids(cited, "cited")
    except ValueError:
        return Coverage("invalid_citations", gap, tuple(sorted(groups)), ())
    missing = tuple(sorted(name for name, ids in groups.items() if not ids & citations & pack))
    extras = tuple(sorted(citations - frozenset().union(*groups.values())))
    if not citations or not citations <= pack:
        decision = "invalid_citations"
    elif reviewed_insufficient:
        decision = "reviewed_insufficient"
    elif gap:
        decision = "missing_packed_premise"
    elif missing:
        decision = "missing_cited_premise"
    else:
        decision = "covered"
    return Coverage(decision, gap, missing, extras)
