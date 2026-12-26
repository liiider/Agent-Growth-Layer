from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=128, pattern=r"^[\w.:-]+$")]
ScopeField = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class EventRequest(BaseModel):
    event_id: Identifier | None = None


class ScopedRequest(EventRequest):
    agent_id: ScopeField
    domain: ScopeField
    intent: ScopeField


class TaskRequest(ScopedRequest):
    task_id: Identifier | None = None
    run_id: Identifier | None = None

    @model_validator(mode="after")
    def valid_task(self) -> Self:
        if (self.task_id is None) != (self.run_id is None):
            raise ValueError("Supply both task_id and run_id or neither.")
        return self


class RuleRef(BaseModel):
    id: Identifier
    version: Identifier


class SelectedRule(RuleRef):
    layer: Literal["verified", "candidate", "seed"]
    position: int = Field(ge=0)
    reason: str
    evidence_refs: list[str] = Field(default_factory=list)
    exam_id: str | None = None
