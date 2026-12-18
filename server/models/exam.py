from typing import Any, Literal

from pydantic import BaseModel, Field

from server.models.tracking import EventRequest, Identifier


class ExamCase(BaseModel):
    input: str = Field(min_length=1, pattern=r"\S")
    context: dict[str, Any] = Field(default_factory=dict)
    actual_output: str | None = None
    tool_result: str | None = None
    execution_id: Identifier | None = None
    expected_behavior: list[str] = Field(default_factory=list)
    forbidden_behavior: list[str] = Field(default_factory=list)


class ExamRequest(EventRequest):
    evaluator: Literal["manual_score", "llm_judge", "checks"] = "manual_score"
    score: float | None = Field(default=None, ge=0, le=1, strict=True)
    cases: list[ExamCase] = Field(default_factory=list, max_length=100)
    skill_version: Identifier | None = None
    case_version: Identifier | None = None
    reviewer: str | None = Field(default=None, max_length=128)
    rationale: str | None = Field(default=None, max_length=4096)
    require_human_review: bool = False


class ExamResponse(BaseModel):
    exam_id: str
    skill_id: str
    skill_version: str
    case_version: str
    completed: bool
    evidence_refs: list[str]
    previous_status: str
    score: float | None
    passed: bool
    failures: list[str]
    new_status: str
