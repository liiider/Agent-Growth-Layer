"""The six host-facing operations. Neither a storage location nor approval is a tool argument."""

from typing import Annotated, Any, ClassVar, Literal

from agent_growth.project import Project
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from server.models.evaluation import Runs
from server.models.experience import RiskLevel
from server.models.feedback import FeedbackType
from server.models.skill import SkillStatus
from server.models.tracking import Identifier, RuleRef
from server.storage import inspection
from server.storage.audit import AuditRepository
from server.storage.events import scope_of

Text = Annotated[str, StringConstraints(min_length=1, max_length=16384, pattern=r"\S")]
Limit = Annotated[int, Field(ge=1, le=100)]
Record = dict[str, Any]


class Operation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    description: ClassVar[str]

    def perform(self, project: Project) -> Record:
        raise NotImplementedError


class GetGuidance(Operation):
    description = "Get local guidance before a task. Use fresh task/run IDs and retry unchanged."
    task_id: Identifier
    run_id: Identifier
    event_id: Identifier | None = None
    message: str = Field(default="", max_length=4096)
    risk_level: RiskLevel = "low"

    def perform(self, project: Project) -> Record:
        result = project.engine().guide(
            **project.config.scope,
            **self.model_dump(exclude={"message"}),
            context={"message": self.message},
        )
        return {
            "id": result.id,
            "task_id": result.task_id,
            "run_id": result.run_id,
            "policy_version": result.policy_version,
            "rules": result.rules,
            "prompt": result.to_prompt(),
        }


class Confirmation(RuleRef):
    model_config = ConfigDict(extra="forbid", strict=True)


class Observations(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    human_edited: bool | None = None
    repeat_error: bool | None = None


class RecordExperience(Operation):
    description = (
        "Record a sanitized outcome. Use returned id/version pairs only for actually applied "
        "rules. Omit injected_rules when unknown. This does not publish a skill."
    )
    task_id: Identifier
    run_id: Identifier
    guidance_id: Identifier
    event_id: Identifier | None = None
    user_input: Text
    agent_output: Text
    feedback: Text | None = None
    injected_rules: list[Confirmation] | None = Field(default=None, max_length=256)
    execution_refs: list[Identifier] = Field(default_factory=list, max_length=64)
    result_status: Literal[
        "success",
        "succeeded",
        "passed",
        "failed",
        "corrected",
        "rejected",
        "cancelled",
        "timeout",
        "error",
        "unknown",
    ] = "unknown"
    risk_level: RiskLevel | None = None
    metadata: Observations = Field(default_factory=Observations)

    def perform(self, project: Project) -> Record:
        return project.engine().learn(**project.config.scope, **self.model_dump(exclude_none=True))


class SubmitFeedback(Operation):
    description = "Attach feedback to an existing experience. Use one stable event_id per note."
    experience_id: Identifier
    event_id: Identifier
    feedback_type: FeedbackType
    content: Text
    score: float | None = Field(default=None, ge=0, le=1)

    def perform(self, project: Project) -> Record:
        engine = project.engine()
        engine.evidence("experience", self.experience_id, **project.config.scope)
        return engine.feedback(**self.model_dump())


class SearchSkills(Operation):
    description = (
        "Find local skill records by literal name and status. Only guidance selects rules."
    )
    query: str = Field(default="", max_length=256)
    status: SkillStatus | None = None
    limit: Limit = 25

    def perform(self, project: Project) -> Record:
        project.check()
        return {
            "skills": inspection.skills(
                project.url, scope_of(project.config), self.query, self.status, self.limit
            )
        }


class GetEvidence(Operation):
    description = "Read a scoped evidence trace without prompts, raw outputs or review notes."
    kind: Literal["experience", "run", "guidance", "cognition", "skill"]
    id: Identifier
    version: Identifier | None = None

    def perform(self, project: Project) -> Record:
        return project.engine().evidence(
            self.kind, self.id, version=self.version, **project.config.scope
        )


class GetGrowthReport(Operation):
    description = "Compare recorded run IDs in groups or inspect the most recent project runs."
    groups: dict[Identifier, Runs] | None = Field(default=None, min_length=1, max_length=16)
    limit: Limit = 25

    def perform(self, project: Project) -> Record:
        engine = project.engine()
        scope = scope_of(project.config)
        summary = AuditRepository(project.url).summary(scope)
        groups = self.groups
        if groups is None:
            runs = inspection.recent_runs(project.url, scope, self.limit)
            if not runs:
                return {"summary": summary, "groups": {}}
            groups = {"recent": runs}
        return {"summary": summary, **engine.evaluate(**project.config.scope, groups=groups)}


OPERATIONS: dict[str, type[Operation]] = {
    "get_guidance": GetGuidance,
    "record_experience": RecordExperience,
    "submit_feedback": SubmitFeedback,
    "search_skills": SearchSkills,
    "get_evidence": GetEvidence,
    "get_growth_report": GetGrowthReport,
}
