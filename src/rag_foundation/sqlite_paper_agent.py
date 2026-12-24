"""Opt-in SQLite WAL evidence reader for the reviewed paper citation Agent."""
from contextlib import closing
from pathlib import Path
import sqlite3

from .paper_document_agent import PaperDocumentAgent, scope
from .safe_document_agent import MAX_CHUNKS, Record

HEAD = "SELECT revision, expected_rows FROM catalog_head WHERE singleton=1"
PAGE = """
SELECT h.revision, e.id, e.edition, e.panel, e.summary, e.source
FROM catalog_head h JOIN evidence e
WHERE h.singleton=1 AND e.id > ?
ORDER BY e.id LIMIT ?
"""


class SQLitePaperAgent:
    """The operator owns the DB, reviewed rows, and monotonically advancing head.

    Latest is current at the final independent head observation, not atomic
    with delivery. As-of pins the head at the first head SELECT, not at method entry;
    it is not a historical archive.
    All writes belong to an external operator, not the Agent.
    """

    _page_query = PAGE
    _agent_class = PaperDocumentAgent

    def __init__(self, path, *, page_size=2, max_pages=8):
        if (type(page_size) is not int or type(max_pages) is not int or
                not 1 <= page_size <= MAX_CHUNKS or not 1 <= max_pages <= MAX_CHUNKS):
            raise ValueError("invalid catalog page bounds")
        self._uri = Path(path).resolve().as_uri() + "?mode=ro"
        self._page_size = page_size
        self._max_pages = max_pages

    def _connect(self):
        return sqlite3.connect(self._uri, uri=True, isolation_level=None, timeout=1)

    @staticmethod
    def _head(db):
        row = db.execute(HEAD).fetchone()
        if not row or any(type(i) is not int for i in row) or row[0] < 1 or not 1 <= row[1] <= MAX_CHUNKS:
            raise ValueError("invalid catalog head")
        return row

    def _after_page(self, attempt, page):
        """No-op in use; the deterministic replay schedules a real writer here."""

    def _record(self, row):
        _, cid, edition, panel, summary, source = row
        return Record(cid, scope(edition), panel, "panel", summary, source)

    def _observe_head(self, trace, phase):
        with closing(self._connect()) as fresh:
            return self._head(fresh)[0]

    def _collect(self, db, trace, attempt):
        db.execute("BEGIN DEFERRED")
        revision, expected = self._head(db)
        trace.update(revision=revision, expected_rows=expected, observed_rows=0,
                     terminal=False, pages=[], pinned_head_at_end=None)
        records, cursor = [], ""
        for page in range(1, self._max_pages + 1):
            rows = db.execute(self._page_query, (cursor, self._page_size + 1)).fetchall()
            more = len(rows) > self._page_size
            rows = rows[:self._page_size]
            ids = [row[1] for row in rows]
            trace["pages"].append({"ids": ids, "revision": revision if not rows else rows[0][0]})
            trace.update(terminal=not more, observed_rows=len(records) + len(rows))
            if any(row[0] != revision for row in rows):
                return "mixed_revision", ()
            if trace["observed_rows"] > expected:
                return "incomplete_catalog", ()
            records.extend(map(self._record, rows))
            self._after_page(attempt, page)
            if not more:
                break
            cursor = ids[-1]
        trace["pinned_head_at_end"] = self._head(db)[0]
        if not trace["terminal"] or len(records) != expected:
            return "incomplete_catalog", ()
        return None, tuple(records)

    def answer(self, request_id, *, mode="latest"):
        if mode not in ("latest", "as_of"):
            raise ValueError("choose latest or as_of")
        result = {"mode": mode, "request": request_id, "status": "stopped", "reason": None,
                  "released_revision": None, "publication": None, "attempts": [], "model_calls": 0}
        for attempt in range(1, (3 if mode == "latest" else 2)):
            trace = {"attempt": attempt, "ranking_attempts": 0, "retrieval_attempts": 0,
                     "renderer_calls": 0, "observed_fresh_head": None, "released": False}
            result["attempts"].append(trace)
            try:
                with closing(self._connect()) as pinned:
                    reason, records = self._collect(pinned, trace, attempt)
                if reason:
                    trace["reason"] = reason
                    break
                if mode == "latest":
                    trace["observed_fresh_head"] = self._observe_head(trace, "before_candidate")
                    if trace["observed_fresh_head"] != trace["revision"]:
                        reason = trace["reason"] = "stale_snapshot"
                        continue

                class CatalogAgent(self._agent_class):
                    _records = records

                    def _render_locator(self, source):
                        trace["renderer_calls"] += 1
                        return super()._render_locator(source)

                candidate = CatalogAgent().answer(request_id)
                trace.update(ranking_attempts=candidate["ranking_attempts"],
                             retrieval_attempts=candidate["retrieval_attempts"])
                if mode == "latest":
                    trace["observed_fresh_head"] = self._observe_head(trace, "after_candidate")
                    if trace["observed_fresh_head"] != trace["revision"]:
                        reason = trace["reason"] = "stale_snapshot"
                        continue
                reason = trace["reason"] = candidate["reason"]
                if candidate["status"] == "answered":
                    trace["released"] = True
                    result.update(status="answered", released_revision=trace["revision"], publication=candidate)
                break
            except (sqlite3.Error, ValueError, TypeError):
                reason = trace["reason"] = "catalog_unavailable_or_invalid"
                break
        result["reason"] = "stale_retry_exhausted" if reason == "stale_snapshot" else reason
        return result
