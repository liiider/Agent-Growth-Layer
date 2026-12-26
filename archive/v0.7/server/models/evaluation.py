"""Evaluation accepts recorded identifiers only. No code or agent endpoint is executable."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from server.models.tracking import Identifier, ScopeField

Runs = Annotated[list[Identifier], Field(min_length=1, max_length=500)]


class EvaluationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: ScopeField
    domain: ScopeField
    intent: ScopeField
    groups: dict[Identifier, Runs] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_samples(self) -> Self:
        ids = [run for group in self.groups.values() for run in group]
        if len(ids) != len(set(ids)):
            raise ValueError("A run can only be counted once per evaluation.")
        return self


class Observation(BaseModel):
    count: int
    observed: int
    rate: float | None


class Failure(BaseModel):
    run_id: str
    reason: str


class GroupReport(BaseModel):
    samples: int
    scored: int
    passed: int
    failed: int
    pass_rate: float | None
    timeouts: int
    errors: int
    injected: int
    injection_unknown: int
    missing_execution: int
    human_edits: Observation
    repeat_errors: Observation
    missing_runs: list[str]
    missing_experiences: list[str]
    unknown_results: list[str]
    failures: list[Failure]


class EvaluationReport(BaseModel):
    groups: dict[str, GroupReport]
