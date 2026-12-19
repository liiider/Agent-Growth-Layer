"""Small immutable decision tables. The embedding host supplies identity and facts."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from server.models.tracking import EventRequest, Identifier
from server.storage.events import digest

Code = Annotated[str, StringConstraints(strict=True, pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Revision = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class Scope(Record):
    agent_id: Identifier
    domain: Identifier
    intent: Identifier

    @property
    def key(self) -> tuple[str, str, str]:
        return self.agent_id, self.domain, self.intent


class Origin(Record):
    run_id: Identifier
    revision: Revision
    role: Code
    allowed_actions: tuple[Code, ...] = Field(max_length=64)
    risk_level: Literal["low", "medium"]


class Contribution(Record):
    contributor: Code
    field: Code
    value: Code
    observed: Code
    correction: Code
    evidence: Identifier
    origin: Origin | None = None

    @model_validator(mode="after")
    def require_concrete_value(self) -> Self:
        if {self.value, self.correction} & {"unknown", "conflict", "defer"}:
            raise ValueError("Unresolved values and actions cannot be published.")
        return self


class Example(Contribution):
    cognition_id: Identifier


class Change(Record):
    value: Code
    current: Code
    proposed: Code
    roles: tuple[Code, ...]
    submissions: int = Field(ge=1)
    workers: int = Field(ge=1)
    sources: tuple[Identifier, ...]


class ChangeSet(Record):
    revision: Revision
    field: Code
    changes: tuple[Change, ...]

    @property
    def conflicted(self) -> bool:
        return len({c.value for c in self.changes}) != len(self.changes)


class Proposal(Record):
    scope: Scope
    skill_id: Identifier
    version: Identifier
    roles: tuple[Code, ...] = Field(min_length=1, max_length=32)
    examples: tuple[Example, ...] = Field(min_length=2, max_length=64)
    require_role_exams: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def check_table(self) -> Self:
        if self.roles != tuple(sorted(set(self.roles))):
            raise ValueError("Use unique roles in sorted order.")
        if len({row.field for row in self.examples}) != 1:
            raise ValueError("Contributions must describe the same field.")
        if len({row.correction for row in self.examples}) < 2:
            raise ValueError("Supply contrasting decisions.")
        if len({row.evidence for row in self.examples}) != len(self.examples):
            raise ValueError("Each example needs independent evidence.")
        if len({row.cognition_id for row in self.examples}) != len(self.examples):
            raise ValueError("Repeated source.")
        if len({row.value for row in self.examples}) != len(self.table_pairs):
            raise ValueError("Conflicting contributions need a reviewer.")
        if self.require_role_exams and len(self.roles) * (len(self.table_pairs) + 1) > 100:
            raise ValueError("Per-role coverage exceeds the 100-case exam limit.")
        return self

    @property
    def table_pairs(self) -> set[tuple[str, str]]:
        return {(r.value, r.correction) for r in self.examples}

    @property
    def field(self) -> str:
        return self.examples[0].field

    @property
    def candidate_name(self) -> str:
        content = self._definition({"skill_id", "version"})
        return f"Standard {self.field} {digest(content)}"

    def _definition(self, exclude: set[str]) -> dict[str, object]:
        # Keep the original publication and skill name hashes for common exams.
        if not self.require_role_exams:
            exclude = exclude | {"require_role_exams"}
        return self.model_dump(mode="json", exclude=exclude)

    @property
    def revision(self) -> str:
        return digest(["decision-standard-v1", self._definition(set())])

    def action(self, value: str | None) -> str | None:
        return next((r.correction for r in self.examples if r.value == value), None)


class ValidationCase(Record):
    value: Code | None
    expected: Code | None
    evidence: Identifier
    role: Code | None = None


class RevisionKey(Record):
    revision: Revision


class FactRequirement(RevisionKey):
    """A field name for an authorized host, never permission to read a source."""

    field: Code


class ReviewIdentity(Record):
    reviewer: Code


class Approval(ReviewIdentity):
    exam_id: Identifier


class Publication(Record):
    review_id: Identifier
    previous: Revision | None


class ReceiptKey(Record):
    run_id: Identifier


class Request(ReceiptKey):
    actor: Code
    role: Code
    facts: dict[Code, Code | None] = Field(max_length=1)
    allowed_actions: tuple[Code, ...] = Field(max_length=64)
    risk_level: Literal["low", "medium", "high"] = "medium"

    @model_validator(mode="after")
    def no_duplicate_permissions(self) -> Self:
        if len(self.allowed_actions) != len(set(self.allowed_actions)):
            raise ValueError("Duplicate action.")
        return self


class Decision(ReceiptKey):
    action: Code | None
    revision: Revision | None
    reason: Literal["matched", "unavailable", "restricted", "unknown"]


class HistoryQuery(RevisionKey):
    after: Identifier | None = None
    limit: int = Field(default=50, strict=True, ge=1, le=64)


class HistoricalDecision(Decision):
    role: Code
    created_at: str


class ReceiptPage(Record):
    items: tuple[HistoricalDecision, ...]
    next_after: Identifier | None


class EvidenceKey(Record):
    evidence: Identifier


class Withdrawal(EventRequest, EvidenceKey):
    reviewer: Code
    reason: Code

    @model_validator(mode="after")
    def require_event(self) -> Self:
        if self.event_id is None:
            raise ValueError("An owner withdrawal needs an explicit event ID.")
        return self


class WithdrawalRecord(Withdrawal):
    created_at: str


class EvidenceUse(RevisionKey):
    skill_id: Identifier
    exam_id: Identifier
    kind: Literal["teaching", "exam"]
    role: Code | None
    latest: bool


class EvidenceImpact(EvidenceKey):
    withdrawal: WithdrawalRecord | None
    uses: tuple[EvidenceUse, ...]
