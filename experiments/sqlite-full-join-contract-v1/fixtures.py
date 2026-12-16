"""Hand-reviewed summaries, scopes and candidate controls; not model output."""
QUERY = "SQLite FULL OUTER JOIN 3.39.0 empty left right row NULL release feature"
SCOPE = "sqlite:3.39.0:full:empty-left:right-null:on-true:left-projection"
CORRECT = {"row_count": 1, "rows": [[None]]}
DOCS = {
    "release": (
        "SQLite 3.39.0 release feature: FULL OUTER JOIN became available.",
        "https://www.sqlite.org/releaselog/3_39_0.html", "version", False,
    ),
    "manual": (
        "SQLite SELECT manual: FULL OUTER JOIN preserves unmatched rows from both sides. "
        "Missing columns on the opposite side are filled with NULL. Applied to an empty "
        "left input and one right row, this makes the projected left cell SQL NULL.",
        "https://www.sqlite.org/lang_select.html#fromclause", SCOPE, False,
    ),
    "test": (
        "SQLite 3.39.0 regression 1.2: projecting the left field from a FULL JOIN "
        "with empty left input and one right NULL row expects one NULL value.",
        "https://github.com/sqlite/sqlite/blob/version-3.39.0/test/joinH.test#L16-L29",
        SCOPE, False,
    ),
    "left": (
        "SQLite LEFT JOIN with empty left input and a single right NULL row returns no rows. "
        "The manual preserves unmatched rows from the left only for this operator.",
        "https://www.sqlite.org/lang_select.html#fromclause",
        SCOPE.replace(":full:", ":left:"), False,
    ),
    "conflict_high": (
        "Synthetic contrary record: SQLite FULL OUTER JOIN 3.39.0 empty left right row NULL "
        "release feature result asserted zero rows on true with left projection.",
        None, SCOPE, True,
    ),
    "conflict_low": (
        "Synthetic SQLite contradiction: this exact case allegedly yields a vacant result.",
        None, SCOPE, True,
    ),
}
# Ordered fields: ID, indexed IDs, top-k, citation IDs, reply, target accept,
# expected typed packed verdict. Every candidate is authored, not predicted.
V, M, T, L, H, X = "release", "manual", "test", "left", "conflict_high", "conflict_low"
CASES = (
    ("manual_only", (V,M), 2, (V,M), CORRECT, True, "accept"),
    ("regression_only", (V,T), 2, (V,T), CORRECT, True, "accept"),
    ("alternate_cited", (V,M,T), 3, (V,T), CORRECT, True, "accept"),
    ("both_cited", (V,M,T), 3, (V,M,T), CORRECT, True, "accept"),
    ("other_operator_uncited", (V,T,L), 3, (V,T), CORRECT, True, "accept"),
    ("release_only", (V,L), 2, (V,L), CORRECT, False, "missing_packed_premise"),
    ("other_operator_cited", (V,M,L), 3, (V,L), CORRECT, False, "missing_cited_premise"),
    ("scope_mixed_extra", (V,M,L), 3, (V,M,L), CORRECT, False, "unreviewed_extra"),
    ("citation_not_in_context", (V,M), 2, (V,T), CORRECT, False, "invalid_citations"),
    ("wrong_string_null", (V,T), 2, (V,T), {"row_count": 1, "rows": [["NULL"]]}, False, "wrong_answer"),
    ("wrong_bool_count", (V,M), 2, (V,M), {"row_count": True, "rows": [[None]]}, False, "wrong_answer"),
    ("wrong_empty_result", (V,T), 2, (V,T), {"row_count": 0, "rows": []}, False, "wrong_answer"),
    ("conflict_packed_uncited", (V,T,H), 3, (V,T), CORRECT, False, "packed_conflict"),
    ("conflict_below_pack", (V,T,X), 2, (V,T), CORRECT, False, "accept"),
    ("same_conflict_at_k3", (V,T,X), 3, (V,T), CORRECT, False, "packed_conflict"),
    ("budget_dropped_witness", (V,M), 1, (V,M), CORRECT, True, "invalid_citations"),
)
