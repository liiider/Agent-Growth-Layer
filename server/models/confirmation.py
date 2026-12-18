"""Source judgements are annotations for offline review, never prompt instructions."""

from typing import Any, Literal, Self

from pydantic import Field, model_validator

from server.models.standard import Code, Record, Revision, Scope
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


class ConfirmationApproval(Record):
    reviewer: Code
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
