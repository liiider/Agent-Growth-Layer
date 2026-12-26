"""Contracts for the host, approved sources and a single model input."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, StringConstraints, model_validator

from server.models.standard import Code, Record, Revision
from server.models.tracking import Identifier
from server.storage.events import digest

Kind = Literal["policy", "task", "state", "tool", "knowledge", "memory"]
Risk = Literal["low", "medium", "high"]
ShortText = Annotated[str, StringConstraints(strict=True, pattern=r"\S", max_length=120)]
Body = Annotated[str, StringConstraints(strict=True, pattern=r"\S", max_length=4_096)]


def _unique(*groups: tuple[str, ...]) -> None:
    if any(len(group) != len(set(group)) for group in groups):
        raise ValueError("Repeated identifier.")


class Member(Record):
    """Issued only by a trusted host. An empty subject list grants no case access."""

    workspace: Code
    actor: Code
    role: Code
    workflows: tuple[Code, ...] = Field(min_length=1, max_length=64)
    subjects: tuple[Identifier, ...] | None = Field(default=None, max_length=1024)
    tools: tuple[Code, ...] = Field(default=(), max_length=64)
    manage: bool = Field(default=False, strict=True)
    attest: bool = Field(default=False, strict=True)
    minimum_risk: Risk = "low"

    @model_validator(mode="after")
    def scope(self) -> Self:
        _unique(self.workflows, self.tools, self.subjects or ())
        return self

    def allows(self, workflow: str, subject: str | None) -> bool:
        return workflow in self.workflows and (
            subject is None or self.subjects is None or subject in self.subjects
        )

    def sees(self, asset: "Asset") -> bool:
        return (
            self.allows(asset.workflow, asset.subject)
            and self.role in asset.roles
            and asset.owner in (None, self.actor)
            and (asset.kind != "tool" or asset.key in self.tools)
        )


class Asset(Record):
    key: Code
    workflow: Code
    kind: Kind
    roles: tuple[Code, ...] = Field(min_length=1, max_length=32)
    title: ShortText
    summary: Body
    detail: Body | None = None
    origin: Identifier | None = None
    owner: Code | None = None
    subject: Identifier | None = None
    slot: Code | None = None
    value: Code | None = None
    expires_at: AwareDatetime | None = None
    when: dict[Code, Code] = Field(default_factory=dict, max_length=16)
    requires: tuple[Code, ...] = Field(default=(), max_length=16)
    links: tuple[Code, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def check_source(self) -> Self:
        _unique(self.roles, self.requires, self.links)
        if self.owner and self.kind != "memory":
            raise ValueError("Only personal notes may have an owner.")
        if self.kind in {"policy", "task", "state"} and self.when:
            raise ValueError("Required roots and facts cannot be conditional.")
        if self.kind == "task" and not self.subject:
            raise ValueError("Task material needs a subject.")
        if self.kind == "state":
            if not (self.slot and self.value and self.subject and self.expires_at):
                raise ValueError("Live facts need a case, field, value and expiry.")
        elif self.value:
            raise ValueError("Only a live fact can assert a field value.")
        if self.slot and self.kind not in {"state", "knowledge"}:
            raise ValueError("Only facts and knowledge may fulfill a requirement.")
        if self.requires and not (self.kind in {"policy", "task"} or self.slot):
            raise ValueError("Only required sources can name prerequisites.")
        if self.kind == "memory" and self.links:
            raise ValueError("Memory cannot initiate a traversal.")
        if self.kind != "knowledge" and self.detail is not None:
            raise ValueError("Only reference materials can defer detail.")
        return self


class Version(Record):
    workspace: Code
    author: Code
    asset: Asset
    at: AwareDatetime
    previous: Revision | None = None
    withdrawn: ShortText | None = None
    revision: Revision

    @classmethod
    def make(
        cls, workspace: str, author: str, asset: Asset, at: datetime,
        previous: str | None = None, withdrawn: str | None = None,
    ) -> Self:
        data = dict(
            workspace=workspace, author=author, asset=asset.model_dump(mode="json"),
            at=at.isoformat(), previous=previous, withdrawn=withdrawn,
        )
        return cls.model_validate({**data, "revision": digest(["context-v1", data])})


class WorkRevisions(Record):
    """Opaque versions the host compares atomically when it executes an action."""

    order: Identifier
    rules: Identifier
    grant: Identifier


class WorkSnapshot(Record):
    """One authorized step. The required keys come from the workflow, before filtering."""

    member: Member
    workflow: Code
    subject: Identifier
    revisions: WorkRevisions
    required: tuple[Code, ...] = Field(min_length=1, max_length=64)
    originals: tuple[Code, ...] = Field(default=(), max_length=16)
    assets: tuple[Asset, ...] = Field(max_length=256)

    @model_validator(mode="after")
    def unique_keys(self) -> Self:
        _unique(self.required, self.originals, tuple(item.key for item in self.assets))
        return self


class ContextRequest(Record):
    run_id: Identifier
    workflow: Code
    subject: Identifier
    goal: Body
    budget: int = Field(default=2048, strict=True, ge=64, le=65536)
    expand: bool = Field(default=True, strict=True)
    details: tuple[Code, ...] = Field(default=(), max_length=16)
    risk: Risk = "low"


class Line(Record):
    key: Code
    kind: Kind
    title: str
    revision: Revision
    reason: str
    path: tuple[Code, ...] = ()
    included: bool = False
    detailed: bool = False


class Packet(Record):
    status: Literal["ready", "blocked"]
    text: str
    budget: int
    used: int
    full: int
    selected: tuple[Code, ...]
    tools: tuple[Code, ...]
    trace: tuple[Line, ...]
    issues: tuple[str, ...]


class ChangeInfo(Record):
    key: Code
    revision: Revision
    previous: Revision | None
    at: AwareDatetime
    author: Code
    reason: str | None


class RunInfo(Record):
    run_id: Identifier
    actor: Code
    role: Code
    at: AwareDatetime
    workflow: Code
    subject: Identifier
    risk: Risk
    transfer_id: Identifier | None
    live: bool = False
    status: Literal["ready", "blocked"]
    budget: int
    full: int
    used: int


class Saved(Record):
    """Keep the decision and dependency stamps. Never archive a copy of the packet."""

    info: RunInfo
    request: ContextRequest
    references: dict[Code, Revision]
    usage: dict[Revision, int]
    stamp: Revision
    revisions: WorkRevisions | None = None


class Delivery(Record):
    transfer_id: Identifier
    run_id: Identifier
    recipient: Code
    role: Code
    purpose: Literal["continue", "review", "approve"]


class Ticket(Delivery):
    sender: Code
    workflow: Code
    subject: Identifier
    risk: Risk
    at: AwareDatetime
    live: bool = False


class Adoption(Record):
    """An operator's choice and its preconditions. This is not proof of execution."""

    run_id: Identifier
    workspace: Code
    workflow: Code
    subject: Identifier
    actor: Code
    role: Code
    decision: Code
    references: dict[Code, Revision] = Field(min_length=1)
    revisions: WorkRevisions
    expires_at: AwareDatetime | None


class WorkEvent(Record):
    witness: Code
    run_id: Identifier
    workflow: Code
    subject: Identifier
    system: Code
    event_id: Identifier
    status: Literal["accepted", "returned", "reversed"]
    reverses: Identifier | None = None
    proposal: Identifier | None = None

    @model_validator(mode="after")
    def check_event(self) -> Self:
        if (self.status == "reversed") != bool(self.reverses):
            raise ValueError("Only a reversal must identify a preceding receipt.")
        if self.proposal and self.status == "accepted":
            raise ValueError("A correction requires an exception.")
        return self


OutcomeStatus = Literal["blocked", "issued", "pending", "accepted", "returned", "reversed",
                        "disputed"]


class Outcome(Record):
    info: RunInfo
    issued: dict[Code, Revision]
    adoption: Adoption | None
    events: tuple[WorkEvent, ...]
    status: OutcomeStatus
