from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from server.models.tracking import EventRequest, Identifier

ReviewObjectType = Literal["experience", "cognition", "skill"]
ReviewDecision = Literal["approve", "reject", "revise", "quarantine"]


class ReviewCreate(EventRequest):
    object_type: ReviewObjectType
    object_id: str = Field(min_length=1)
    decision: ReviewDecision
    reviewer: str = Field(min_length=1, max_length=128, pattern=r"\S")
    skill_version: Identifier | None = None
    exam_id: Identifier | None = None
    notes: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReviewResponse(BaseModel):
    review_id: str
    skill_version: str | None = None
    exam_id: str | None = None
    object_type: ReviewObjectType
    object_id: str
    decision: ReviewDecision
    reviewer: str
    notes: str
    new_status: str | None = None
