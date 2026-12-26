"""One authorized observation, shared by both human and MCP clients."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from agent_growth import ConflictError, GrowthEngine, NotFoundError
from agent_growth.context import Asset, Member, Packet, WorkSnapshot
from agent_growth.handoff import GetContext, database_path, parse_request
from agent_growth.project import MAX_REQUEST_SIZE, _plain, parse_object

from server.storage.events import digest

from . import hints
from .evidence import read
from .github import Pull, Row
from .ledger import Ledger, references
from .policy import Profile


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def load_profile(root: Path) -> Profile:
    _plain(root, folder=True)
    path = root / "pr.json"
    _plain(path)
    with path.open("rb") as stream:
        return Profile.model_validate(parse_object(stream.read(MAX_REQUEST_SIZE + 1).decode()))


def compare(profile: Profile, old: Row, current: Row, items: list[Row]) -> list[str]:
    """Compare only keys visible now. Never expose a removed job name."""
    changes = []
    for rule, item in zip(profile.checks, items, strict=True):
        key = rule.key
        prior, value = old.get(key, {}), current[key]
        before = {k: v for k, v in prior.items() if k != "previous"}
        if before != value:
            changes.append(f"{rule.workflow}:{rule.job}")
        last = prior.get("previous")
        if before.get("reason") == "success" and before != value:
            last = before
        if not last or last == value:
            continue
        value["previous"] = last
        item["previous"] = {k: v for k, v in last.items() if v is not None}
        if item["reason"] in ("no_run", "no_job", "definition_changed", "unverified_merge") and (
            item["reason"] == "definition_changed"
            or any(last.get(k) != value[k] for k in ("head", "base", "merge", "blob"))
        ):
            item["status"] = "invalidated"
    return changes


def snapshot(
    profile: Profile, member: Member, pr: Pull, items: list[Row], guide: str,
) -> WorkSnapshot:
    subject = str(pr.number)
    scope: Row = dict(workflow="pr", roles=(member.role,), subject=subject)
    task: Row = dict(repository=profile.repository, pr=pr.number, state=pr.state,
                     head=pr.head, base=pr.base, merge=pr.merge, role=member.role)
    if member.role == "reviewer":
        task["definitions"] = list({
            c.workflow: dict(workflow=c.workflow, path=c.path, blob=c.blob)
            for c in profile.checks
        }.values())
    if profile.guide:
        task["guide"] = profile.guide.model_dump()
    assets = [Asset(**scope, kind="task", key="pull", title="PR", summary=compact(task))]
    for i, item in enumerate(items):
        assets.append(Asset(**scope, kind="policy", key=f"check{i}", title=item["job"],
                            summary=compact(item)))
    required = tuple(asset.key for asset in assets)
    if profile.guide and len(guide) <= 4096:
        assets.append(Asset(**scope, kind="knowledge", key="guide", title=profile.guide.path,
                            origin=profile.guide.path, summary="Repository guide", detail=guide))
    rules = digest([c.model_dump() for c in profile.checks])
    return WorkSnapshot.model_validate(dict(
        member=member, workflow="pr", subject=subject, required=required, assets=assets,
        revisions=dict(order=digest([task, items, rules]), rules=rules, grant=profile.grant),
    ))


def present(packet: Packet, run_id: str, observed: datetime, budget: int) -> Row:
    if packet.status != "ready":
        return dict(status="blocked", run_id=run_id, issues=list(packet.issues))
    raw = json.loads(packet.text)
    report = json.loads(raw["tasks"]["pull"])
    items = [json.loads(v) for v in raw["policies"].values()]
    if report["role"] == "developer":
        items.sort(key=lambda c: c["status"] == "reusable")
    passed = sum(c["status"] == "reusable" for c in items)
    report.update(
        observed_at=observed.isoformat(), coverage=dict(passed=passed, required=len(items)),
        checks=items, complete=bool(items) and passed == len(items),
    )
    if "guide" in raw.get("evidence", {}):
        report["excerpt"] = raw["evidence"]["guide"].partition("\n")[2]
    if len(compact(report).encode()) > budget:
        report.pop("excerpt", None)
    size = len(compact(report).encode())
    if size > budget:
        return dict(status="blocked", run_id=run_id, issues=["budget"])
    return dict(status="ready", run_id=run_id, context=report, bytes=size,
                expanded="excerpt" in report)


class Review:
    def __init__(self, root: Path, *, transport: httpx.BaseTransport | None = None):
        self.root, self.transport = root, transport
        profile = load_profile(root)
        self.grant = profile.grant
        self.member = Member(
            workspace="pr-" + self.grant[:48], actor=profile.actor, role=profile.role,
            subjects=profile.subjects, workflows=("pr",),
        )
        self.database = database_path(root)
        self.engine = GrowthEngine(self.database)
        self.ledger = Ledger(self.database, self.grant)

    def observe(self, profile: Profile, subject: str) -> tuple[Pull, list[Row], str, datetime]:
        return read(profile, subject, self.transport)

    def call(self, name: str, args: Row) -> Row:
        request = parse_request(name, args)
        profile = load_profile(self.root)
        if profile.grant != self.grant:
            raise NotFoundError("Scope changed.")
        if isinstance(request, GetContext):
            subject, run_id = request.subject, uuid4().hex
            prior = self.ledger.last(subject)
        else:
            run_id = request.run_id
            subject, prior = self.ledger.owned(run_id)
        if not self.member.allows("pr", subject):
            raise NotFoundError("Outside scope.")
        # Do network reads before opening a SQLite write transaction.
        pr, items, guide, at = self.observe(profile, subject)
        if profile != load_profile(self.root) or str(pr.number) != subject:
            raise NotFoundError("Work changed.")
        refs = references(pr, profile, items)
        changes = compare(profile, prior, refs, items)
        work = snapshot(profile, self.member, pr, items, guide)
        session = self.engine.context(reader=lambda *_: work, **self.member.model_dump())
        if isinstance(request, GetContext):
            packet = session.pack(
                run_id=run_id, workflow="pr", subject=subject, budget=profile.budget,
                goal="Verify declared checks only.", details=["guide"] if request.expand else [],
            )
        else:
            try:
                packet = session.resolve(run_id)
            except ConflictError:
                return dict(status="blocked", run_id=run_id, issues=["changed"], changes=changes)
        response = present(packet, run_id, at, profile.budget)
        if response.get("expanded"):
            sources = hints.locate(profile, subject, work.assets[-1])
            annotated = dict(response["context"], located_by=sources)
            size = len(compact(annotated).encode())
            if sources and size <= profile.budget:
                response.update(context=annotated, bytes=size)
            if profile != load_profile(self.root):
                raise NotFoundError("Scope changed.")
        if isinstance(request, GetContext) and response["status"] == "ready":
            self.ledger.record(run_id, subject, at, refs, items)
        return response
