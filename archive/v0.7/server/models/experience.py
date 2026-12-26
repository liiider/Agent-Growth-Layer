from typing import Any, Literal, Self

from pydantic import BaseModel, Field, model_validator

from server.models.tracking import Identifier, RuleRef, TaskRequest

RiskLevel = Literal["low", "medium", "high"]
ExtractionStatus = Literal["queued", "retrying", "processing", "succeeded", "failed"]


class ExperienceCreate(TaskRequest):
    guidance_id: Identifier | None = None
    injected_rules: list[RuleRef] | None = Field(default=None, max_length=256)
    execution_refs: list[Identifier] = Field(default_factory=list, max_length=64)
    user_input: str = Field(min_length=1)
    agent_output: str = Field(min_length=1)
    tools_used: list[str] = Field(default_factory=list)
    retrieved_context: list[str] = Field(default_factory=list)
    feedback: str | None = None
    result_status: str = "unknown"
    risk_level: RiskLevel | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def valid_links(self) -> Self:
        if (self.guidance_id is None) != (self.run_id is None):
            raise ValueError("A linked experience requires task_id, run_id and guidance_id.")
        if self.injected_rules is not None:
            if self.guidance_id is None:
                raise ValueError("Injected rules require a linked guidance request.")
            if len({rule.id for rule in self.injected_rules}) != len(self.injected_rules):
                raise ValueError("Each rule may only be confirmed once.")
        return self


class ExperienceCreateResponse(BaseModel):
    experience_id: str
    status: Literal["received"]
    extraction_status: ExtractionStatus


class ExperienceRead(BaseModel):
    id: str
    task_id: str | None = None
    run_id: str | None = None
    guidance_id: str | None = None
    event_id: str | None = None
    injected_rules: list[RuleRef] | None = None
    execution_refs: list[str] = Field(default_factory=list)
    agent_id: str
    domain: str
    intent: str
    user_input: str
    agent_output: str
    tools_used: list[str]
    retrieved_context: list[str]
    feedback: str | None
    result_status: str
    risk_level: RiskLevel
    extraction_status: ExtractionStatus
    cognition_ids: list[str]
    metadata: dict[str, Any]
    created_at: str
    updated_at: str


class ExperienceRetryResponse(BaseModel):
    experience_id: str
    extraction_status: ExtractionStatus
