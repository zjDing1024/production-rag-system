"""Exact comparison of two reviewed, edition-bound table cells."""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from types import MappingProxyType

from .paper_document_agent import PaperDocumentAgent
from .safe_document_agent import Intent, Record
from .scope_gate import Scope
from .sqlite_paper_agent import SQLitePaperAgent


@dataclass(frozen=True)
class Comparison:
    table: str
    page: int
    rows: tuple[str, str]
    metric: str | None
    unit: str = "reported_score"

    def scope(self, row):
        return Scope("documentation", self.table, f"page {self.page}/{row}/{self.metric}", "published")


class TableCatalog(SQLitePaperAgent):
    _page_query = """
    SELECT h.revision,e.id,e.table_url,e.page,e.row_label,e.metric,e.value,e.unit
    FROM catalog_head h JOIN cells e WHERE h.singleton=1 AND e.id > ?
    ORDER BY e.id LIMIT ?
    """

    def _record(self, row):
        _, cid, table, page, label, metric, value, unit = row
        scope = Comparison(table, page, (label, label), metric).scope(label)
        return Record(cid, scope, value, unit,
                      f"{label} {metric} reported score {value}", table)

    def __init__(self, path, request):
        if (not isinstance(request, Comparison) or not request.table.startswith("https://doi.org/")
                or type(request.page) is not int or request.page < 1
                or not isinstance(request.rows, tuple) or len(request.rows) != 2
                or any(not isinstance(row, str) or not row.strip() or len(row) > 64 for row in request.rows)
                or not isinstance(request.unit, str)):
            raise ValueError("invalid typed table request")
        super().__init__(path, page_size=2)

        class TableAgent(PaperDocumentAgent):
            _intents = MappingProxyType({
                str(i): Intent(request.scope(row), f"{row} {request.metric} reported score")
                for i, row in enumerate(request.rows)
            })
            _expected_sources = MappingProxyType({"0": request.table, "1": request.table})
            _clarify_intents = frozenset()

            def answer(self, request_id):
                result = dict(status="stopped", reason=None, answer=None, citations=[],
                              ranking_attempts=0, retrieval_attempts=0)
                if request.metric not in ("MAE", "RMSE"):
                    return dict(result, reason="metric_required")
                if len(set(request.rows)) != 2:
                    return dict(result, reason="distinct_rows_required")
                values, citations = [], []
                for i, row in enumerate(request.rows):
                    if sum(r.scope == request.scope(row) for r in self._records) != 1:
                        return dict(result, reason="missing_or_ambiguous_cell")
                    checked = super().answer(str(i))
                    for counter in ("ranking_attempts", "retrieval_attempts"):
                        result[counter] += checked[counter]
                    if checked["status"] != "answered":
                        return dict(result, reason=checked["reason"])
                    answer = checked["answer"]
                    if answer["unit"] != request.unit:
                        return dict(result, reason="unit_not_established")
                    try:
                        value = Decimal(answer["value"])
                    except (InvalidOperation, TypeError):
                        return dict(result, reason="invalid_score")
                    # Keep bounded, exact finite decimals, never binary floating point.
                    if (not value.is_finite() or value < 0 or value.adjusted() > 9
                            or value.as_tuple().exponent < -9):
                        return dict(result, reason="invalid_score")
                    values.append(value)
                    citations.append(dict(checked["citations"][0], page=request.page,
                                          row=row, metric=request.metric, value=str(value),
                                          unit=request.unit))
                left, right = values
                return dict(result, status="answered", reason="reviewed_comparison",
                            answer={"difference": str(left-right), "metric": request.metric,
                                    "unit": request.unit,
                                    "winner": request.rows[0 if left < right else 1] if left != right else None},
                            citations=citations)

        self._agent_class = TableAgent
