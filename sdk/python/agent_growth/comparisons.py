"""Learn a proposed ordering from reviewed choices. No text, actions or automatic publication."""

from typing import Any, Literal

from pydantic import Field

from server.models.standard import Code, Record, Revision
from server.models.tracking import Identifier
from server.storage.events import digest

__all__ = ["ComparisonPlan", "review_comparisons"]

Relation = Literal["lt", "eq", "gt"]
Winner = Literal["left", "right"]


class _Pair(Record):
    workflow: Identifier
    revision: Revision
    signs: dict[Code, Relation] = Field(max_length=16)


class _Review(_Pair):
    run_id: Identifier
    winner: Literal["left", "right", "neither"]


class _Operation(Record):
    field: Code
    direction: Literal["min", "max"]

    def choose(self, pair: _Pair) -> Winner | None:
        relation = pair.signs.get(self.field)
        if relation is None or relation == "eq":
            return None
        return "left" if (relation == "lt") == (self.direction == "min") else "right"


class ComparisonPlan(Record):
    """A proposal for offline evaluation. A positive support count is not an approval."""

    workflow: Identifier
    revision: Revision
    history_sha256: Revision
    tasks: int
    support: int
    operations: tuple[_Operation, ...]

    def preview(
        self, *, workflow: str, revision: str, signs: dict[str, str],
    ) -> Winner | None:
        """Predict only when all surviving explanations can decide and agree."""
        pair = _Pair.model_validate({"workflow": workflow, "revision": revision, "signs": signs})
        if pair.workflow != self.workflow or pair.revision != self.revision:
            raise ValueError("Review this workflow and revision separately.")
        results: set[Winner | None] = {op.choose(pair) for op in self.operations}
        return results.pop() if len(results) == 1 else None


def _support(op: _Operation, reviews: list[_Review]) -> int:
    seen = set()
    matched = 0
    for row in reviews:
        selected = op.choose(row)
        if selected is None:
            continue
        if selected != row.winner:
            return 0
        seen.add(selected)
        matched += 1
    return matched if matched >= 3 and len(seen) == 2 else 0


def review_comparisons(observations: list[dict[str, Any]]) -> ComparisonPlan:
    """Infer a field and direction from independent, verified choices for the same task.

    For each known field, supply how the left value compares to the right (lt, eq, gt).
    Omit unavailable fields. The host owns the evidence, outcome and comparison semantics.
    Rebuild after any change to evidence or authorization. Never use as an execution grant.
    """
    if not isinstance(observations, list) or not observations:
        raise ValueError("Supply completed comparisons.")
    rows = [_Review.model_validate(row) for row in observations]
    if len({(row.workflow, row.revision) for row in rows}) != 1:
        raise ValueError("Use a single workflow and revision.")
    if len({row.run_id for row in rows}) != len(rows):
        raise ValueError("A task cannot contribute twice.")
    fields = {field for row in rows for field in row.signs}
    if len(fields) > 16:
        raise ValueError("Use at most 16 comparable fields per revision.")
    counts: dict[_Operation, int] = {}
    for field in sorted(fields):
        for direction in ("min", "max"):
            op = _Operation(field=field, direction=direction)
            counts[op] = _support(op, rows)
    best = max(counts.values(), default=0)
    rows.sort(key=lambda r: r.run_id)
    return ComparisonPlan(
        workflow=rows[0].workflow, revision=rows[0].revision, tasks=len(rows), support=best,
        history_sha256=digest([r.model_dump(mode="json") for r in rows]),
        operations=tuple(op for op, count in counts.items() if best and count == best),
    )
