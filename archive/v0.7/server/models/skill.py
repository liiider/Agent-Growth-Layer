from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from server.models.tracking import EventRequest, Identifier, ScopedRequest

SkillStatus = Literal[
    "seed",
    "candidate",
    "testing",
    "needs_review",
    "verified",
    "failed",
    "deprecated",
    "quarantined",
]


RuleText = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]


class SkillBuildRequest(ScopedRequest):
    name: RuleText
    cognition_ids: list[Identifier] = Field(min_length=1, max_length=100)


class LatestExam(BaseModel):
    exam_id: str
    evaluator: str
    skill_version: str
    completed: bool
    case_version: str
    reviewer: str | None
    evidence_refs: list[str]
    score: float | None
    passed: bool
    status_before: str
    status_after: str
    failures: list[str]
    created_at: str


class SkillRead(BaseModel):
    id: str
    agent_id: str
    name: str
    domain: str
    intent: str
    status: SkillStatus
    weight: str
    confidence: float
    version: str
    review_required: bool = False
    procedure: list[str]
    constraints: list[str]
    error_patterns: list[str]
    negative_examples: list[str]
    tool_policy: list[str]
    output_guidance: list[str]
    evidence_refs: list[str]
    exam_score: float | None
    latest_exam: LatestExam | None
    created_at: str
    updated_at: str


class SkillBuildResponse(BaseModel):
    skill: SkillRead


class SkillUpdateRequest(EventRequest):
    model_config = ConfigDict(extra="forbid")

    skill_version: Identifier | None = None
    name: RuleText | None = None
    procedure: list[RuleText] | None = Field(default=None, min_length=1)
    constraints: list[RuleText] | None = None
    output_guidance: list[RuleText] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class SkillStatusUpdate(EventRequest):
    skill_version: Identifier | None = None
    status: SkillStatus
