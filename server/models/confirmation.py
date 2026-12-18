"""Source judgements are annotations for offline review, never prompt instructions."""

from typing import Annotated, Any, Literal, Self

from pydantic import Field, model_validator

from server.models.standard import Code, Record, ReviewIdentity, Revision, Scope
from server.models.tracking import Identifier
from server.storage.events import digest


class Shortlist(Record):
    scope: Scope
    run_id: Identifier
    actor: Code
    role: Code
    revision: Revision
    candidates: tuple[Identifier, ...] = Field(min_length=1, max_length=256)
    shown: tuple[Identifier, ...] = Field(max_length=5)
    risk_level: Literal["low", "medium"] = "medium"

    @model_validator(mode="before")
    @classmethod
    def ordered(cls, data: Any) -> Any:
        if not isinstance(data, dict) or not all(
            isinstance(data.get(key), list | tuple) for key in ("shown", "candidates")
        ):
            raise ValueError("Use ordered lists of opaque source IDs.")
        return data

    @model_validator(mode="after")
    def contained(self) -> Self:
        if (len(set(self.candidates)) != len(self.candidates)
                or len(set(self.shown)) != len(self.shown)
                or not set(self.shown).issubset(self.candidates)):
            raise ValueError("Duplicates or unauthorized sources.")
        return self

    @property
    def fingerprint(self) -> str:
        return digest(["source-list-1", self.model_dump(mode="json")])


class Claim(Record):
    fingerprint: Revision
    source: Identifier
    evidence: Identifier
    missed: bool = Field(strict=True)


class Confirmation(Claim):
    cognition_id: Identifier

    @property
    def approval(self) -> dict[str, str]:
        return {"confirmation": digest(self.model_dump(mode="json"))}


class ReviewedSource(Confirmation):
    review_id: Identifier


class ConfirmationApproval(ReviewIdentity):
    event_id: Identifier


class SourceKey(Record):
    cognition_id: Identifier


class Dependency(Record):
    receipt: Shortlist
    label: ReviewedSource
    authorized: tuple[Identifier, ...]


class Artifact(Record):
    revision: Revision
    dependencies: tuple[Dependency, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len(self.dependencies) != len({v.label.cognition_id for v in self.dependencies}):
            raise ValueError("Use each source confirmation once per artifact.")
        return self


Score = Annotated[int, Field(strict=True, ge=0, le=1000)]


class ReviewTask(Record):
    receipt: Shortlist
    model: Revision
    trained_by: tuple[Code, ...] = Field(min_length=1)
    authorized: tuple[Identifier, ...]
    scores: dict[Identifier, Score] = Field(max_length=256)

    @model_validator(mode="after")
    def peer_predictions(self) -> Self:
        if (self.receipt.actor in self.trained_by
                or len(self.trained_by) != len(set(self.trained_by))):
            raise ValueError("Supply the distinct other contributors to these predictions.")
        if not self.scores.keys() <= set(self.receipt.candidates):
            raise ValueError("Cannot score outside the original shortlist.")
        return self


class ReviewBatch(Record):
    tasks: tuple[ReviewTask, ...]
    limit: int = Field(strict=True, ge=1)

    @model_validator(mode="after")
    def comparable(self) -> Self:
        if (len({t.receipt.run_id for t in self.tasks}) != len(self.tasks)
                or len({t.receipt.revision for t in self.tasks}) > 1):
            raise ValueError("Supply distinct runs for a single retrieval revision.")
        return self


class ReviewSuggestion(Record):
    run_id: Identifier
    actor: Code
    role: Code
    source: Identifier
    score: Score
    model: Revision
