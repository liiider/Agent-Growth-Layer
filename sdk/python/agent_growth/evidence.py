"""Advisory limits for an already authorized, scored shortlist. No automatic deployment."""

from statistics import fmean
from typing import Annotated, Any, Self

from pydantic import Field, model_validator

from server.models.standard import Record, Revision
from server.models.tracking import Identifier
from server.storage.events import digest

__all__ = ["EvidenceBudget", "review_budget"]

Score = Annotated[int, Field(strict=True, ge=0, le=1000)]
Rank = Annotated[int, Field(strict=True, ge=1, le=5)]


class _List(Record):
    workflow: Identifier
    revision: Revision
    scores: tuple[Score, ...] = Field(max_length=5)

    @model_validator(mode="before")
    @classmethod
    def ordered(cls, value: Any) -> Any:
        if not isinstance(value, dict) or any(
            not isinstance(value[k], list | tuple) for k in ("scores", "hits") if k in value
        ):
            raise ValueError("Use an ordered list of ranks or scores.")
        return value

    def prefix(self, cutoff: int) -> int:
        for index in range(len(self.scores), 0, -1):
            if self.scores[index - 1] >= cutoff:
                return index
        return min(1, len(self.scores))


class _Audit(_List):
    run_id: Identifier
    required: int = Field(strict=True, ge=1)
    reference_hits: int = Field(strict=True, ge=0, le=5)
    hits: tuple[Rank, ...] = Field(max_length=5)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.reference_hits > self.required or len(self.hits) > self.required
                or tuple(sorted(set(self.hits))) != self.hits
                or max(self.hits, default=0) > len(self.scores)):
            raise ValueError("Use distinct ascending positions and valid hit counts.")
        return self


class EvidenceBudget(Record):
    """An offline proposal for one workflow and scoring revision. A host must still review it."""

    workflow: Identifier
    revision: Revision
    history_sha256: Revision
    tasks: int
    min_gain_bps: int
    reference_all: float
    reference_recall: float
    available: int
    cutoff: Score | None = None
    kept: int | None = None
    projected_all: float | None = None
    projected_recall: float | None = None
    gained: int | None = None
    regressed: int | None = None

    def preview(self, *, workflow: str, revision: str, scores: list[int]) -> int | None:
        """Return a prefix length. None means keep the host's original selection."""
        request = _List.model_validate({
            "workflow": workflow, "revision": revision, "scores": scores,
        })
        if request.workflow != self.workflow or request.revision != self.revision:
            raise ValueError("Recalibrate for the requested workflow or scoring revision.")
        return request.prefix(self.cutoff) if self.cutoff is not None else None


def _project(rows: list[_Audit], cutoff: int) -> dict[str, Any]:
    gained = lost = kept = complete = 0
    recall = []
    for row in rows:
        limit = row.prefix(cutoff)
        hits = sum(rank <= limit for rank in row.hits)
        before, after = row.reference_hits == row.required, hits == row.required
        gained += after and not before
        lost += before and not after
        complete += after
        kept += limit
        recall.append(hits / row.required)
    return {"cutoff": cutoff, "kept": kept, "projected_all": complete / len(rows),
            "projected_recall": fmean(recall), "gained": gained, "regressed": lost}


def review_budget(
    observations: list[dict[str, Any]], *, min_gain_bps: int = 200,
) -> EvidenceBudget:
    """Calibrate with completed tasks excluded from training. Scores are integers in [0, 1000].

    Each record supplies workflow, revision digest, run_id, required evidence count,
    reference_hits, scores and 1-based hits. Compare a proposed order to the original
    list. Check on future tasks separately before approving any change.
    """
    if type(min_gain_bps) is not int or not 0 <= min_gain_bps <= 10_000:
        raise ValueError("Supply an integer improvement in basis points.")
    if not isinstance(observations, list) or not observations:
        raise ValueError("Supply historical evidence observations.")
    audits = [_Audit.model_validate(item) for item in observations]
    if len({(r.workflow, r.revision) for r in audits}) != 1:
        raise ValueError("Use one workflow and one scoring revision.")
    if len({r.run_id for r in audits}) != len(audits):
        raise ValueError("A task cannot contribute twice.")
    rows = sorted(audits, key=lambda r: r.run_id)
    reference = fmean(r.reference_hits / r.required for r in rows)
    # Raising the threshold can only shorten the prefix, so both metrics are monotone.
    low, high = 0, 1000
    best = {}
    while low <= high:
        cutoff = (low + high) // 2
        proposal = _project(rows, cutoff)
        net = proposal["gained"] - proposal["regressed"]
        if (net * 10_000 >= min_gain_bps * len(rows)
                and proposal["projected_recall"] >= reference):
            best = proposal
            low = cutoff + 1
        else:
            high = cutoff - 1
    return EvidenceBudget(
        workflow=rows[0].workflow, revision=rows[0].revision, tasks=len(rows),
        history_sha256=digest([r.model_dump(mode="json") for r in rows]),
        min_gain_bps=min_gain_bps, reference_recall=reference,
        reference_all=fmean(r.reference_hits == r.required for r in rows),
        available=sum(len(r.scores) for r in rows), **best,
    )
