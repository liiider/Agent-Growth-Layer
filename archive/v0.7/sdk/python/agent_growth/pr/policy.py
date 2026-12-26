"""Host-approved scope. A discovered job never activates itself."""

import re
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import Field, StringConstraints, model_validator

from server.models.standard import Code, Record
from server.storage.events import digest

Repo = Annotated[str, StringConstraints(
    pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}$",
)]
Number = Annotated[str, StringConstraints(strict=True, pattern=r"^[1-9][0-9]{0,9}$")]
ID = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]
Sha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40}$")]
Document = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,80}\.md$")]
Workflow = Annotated[str, StringConstraints(pattern=r"^\.github/workflows/[\w.-]{1,100}\.ya?ml$")]
Role = Literal["developer", "reviewer"]
MERGE_NAME = ("AGL ${{ github.event.pull_request.number }} "
              "${{ github.event.pull_request.head.sha }} "
              "${{ github.event.pull_request.base.sha }} ${{ github.sha }}")


class Guide(Record):
    path: Document
    commit: Sha
    blob: Sha


class Check(Record):
    workflow: ID
    path: Workflow
    blob: Sha
    job: str = Field(pattern=r"^[^\p{C}]{1,120}$")
    target: Literal["head", "merge"]
    merge_name: bool = Field(default=False, strict=True)

    @property
    def key(self) -> str:
        return digest([self.workflow, self.job])


class Scope(Record):
    repository: Repo
    repository_id: ID
    user: ID | None = None
    guide: Guide | None = None
    checks: tuple[Check, ...] = Field(max_length=100)

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if self.repository.split("/")[1] in (".", ".."):
            raise ValueError("Invalid repository.")
        if len({c.key for c in self.checks}) != len(self.checks):
            raise ValueError("Repeated check.")
        if len({(c.workflow, c.path, c.blob) for c in self.checks}) != len(
            {c.workflow for c in self.checks}
        ):
            raise ValueError("Conflicting workflow versions.")
        return self


class Proposal(Scope):
    reference: Sha
    unavailable: int = Field(default=0, ge=0)
    workflows: tuple[Workflow, ...] = Field(max_length=100)

    @property
    def revision(self) -> str:
        return digest(self.model_dump(mode="json"))


class Profile(Scope):
    checks: tuple[Check, ...] = Field(min_length=1, max_length=32)
    workspace: Code = "default"
    actor: Code
    role: Role
    subjects: tuple[Number, ...] | None = Field(default=None, max_length=1024)
    budget: int = Field(default=8192, ge=64, le=65536, strict=True)

    @property
    def grant(self) -> str:
        return digest([self.workspace, self.repository_id, self.repository, self.user,
                       self.actor, self.role, self.subjects])


def confirm(proposal: Proposal, selected: list[int], **binding: Any) -> Profile:
    if not selected or any(i < 1 or i > len(proposal.checks) for i in selected):
        raise ValueError("Select from the reviewed list.")
    scope = proposal.model_dump(include=set(Scope.model_fields) - {"checks"})
    return Profile(**scope,
                   checks=tuple(proposal.checks[i - 1] for i in selected), **binding)


def inspect_workflow(raw: str) -> dict[str, str]:
    """Conservative discovery. The maintainer still reviews the exact pinned YAML."""
    if len(raw) > 131072 or any(isinstance(t, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken))
                               for t in yaml.scan(raw)):
        return {}
    spec = yaml.load(raw, Loader=yaml.BaseLoader)
    if not isinstance(spec, dict) or not isinstance(spec.get("jobs"), dict):
        return {}
    events = spec.get("on")
    if events != "pull_request" and not (
        isinstance(events, (dict, list)) and "pull_request" in events
    ):
        return {}
    choices: dict[str, str] = {}
    seen = set()
    for key, job in spec["jobs"].items():
        if not isinstance(job, dict):
            continue
        name = job.get("name", key)
        if not isinstance(name, str) or "${{" in name:
            continue
        if name in seen:
            choices.pop(name, None)
            continue
        seen.add(name)
        steps = job.get("steps")
        if not isinstance(steps, list) or "strategy" in job or "uses" in job:
            continue
        uses = [s for s in steps if isinstance(s, dict)
                and str(s.get("uses", "")).lower().startswith("actions/checkout@")]
        if len(uses) != 1 or "if" in uses[0] or "continue-on-error" in uses[0]:
            continue
        params = uses[0].get("with", {})
        if not isinstance(params, dict) or {"repository", "path"} & params.keys():
            continue
        ref = re.sub(r"\s+", "", str(params.get("ref", "")))
        if ref == "${{github.event.pull_request.head.sha}}":
            choices[name] = "head"
        elif ref in ("", "${{github.sha}}"):
            choices[name] = "merge_name" if spec.get("run-name") == MERGE_NAME else "merge"
    return choices
