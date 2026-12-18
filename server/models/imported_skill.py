from pydantic import BaseModel, Field

from server.models.tracking import ScopedRequest


class PromptImportRequest(ScopedRequest):
    prompt: str = Field(min_length=1)


class ImportedSkill(BaseModel):
    id: str
    name: str
    status: str
    agent_id: str
    domain: str
    intent: str
    procedure: list[str]
    constraints: list[str]
    evidence_refs: list[str]
    weight: str = "medium"
    confidence: float = 0.7


class PromptImportResponse(BaseModel):
    skill: ImportedSkill
