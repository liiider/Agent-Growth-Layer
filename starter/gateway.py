"""One read-only contract for shell clients and MCP clients."""

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from agent_growth import GrowthEngine, NotFoundError
from agent_growth.boundary import guarded
from agent_growth.context import Asset, Member, Packet, WorkSnapshot
from agent_growth.project import MAX_REQUEST_SIZE, _plain
from pydantic import Field

from research.context_assembly.bridge import SagHits
from server.models.standard import Record
from server.models.tracking import Identifier
from server.storage.events import digest

from .source import Row, Source


class GetContext(Record):
    subject: Identifier
    expand: bool = Field(default=False, strict=True)


class RecheckContext(Record):
    run_id: Identifier


TOOLS = {
    "get_context": (GetContext, "Read the authorized step. Use expand for a source passage."),
    "recheck_context": (RecheckContext, "Re-read the same step. Stop on any error or block."),
}


def _basis(item: Row, scope: dict[str, Any]) -> Asset:
    brief = Asset.model_validate(dict(
        **scope, kind="knowledge", key="basis", title="核对依据", summary=item.basis, slot="basis",
    ))
    guide = item.guide
    if not guide:
        return brief
    try:
        material = Asset.model_validate({
            **brief.model_dump(), "title": guide["title"],
            "detail": guide["detail"], "origin": guide["origin"],
        })
        if not material.origin or not material.detail:
            return brief
        # Known source IDs work without search. If a search result was used, verify it.
        if "hits" in guide and not SagHits.model_validate(
            guide["hits"]
        ).requested_details([material]):
            return brief
        return material
    except (KeyError, ValueError):
        return brief  # Optional search never supplies a requirement.


class Gateway:
    def __init__(self, root: Path, *, transport: httpx.BaseTransport | None = None):
        self.source = Source(root, transport)
        state = root / ".agl"
        state.mkdir(mode=0o700, exist_ok=True)
        _plain(state, folder=True)
        database = state / "context.db"
        try:
            with database.open("xb"):
                pass
        except FileExistsError:
            _plain(database)
        self.session = GrowthEngine(database).context(
            reader=self.read, **self.source.member.model_dump(),
        )

    def read(self, member: Member, workflow: str, subject: str) -> WorkSnapshot:
        profile = self.source.profile
        if member != self.source.member or workflow != profile.workflow:
            raise PermissionError
        row = self.source.load(subject)
        scope: dict[str, Any] = dict(workflow=workflow, roles=(member.role,))
        assets = [
            Asset(**scope, kind="task", key="progress", title="进度", subject=subject,
                  summary=row.progress),
            Asset(**scope, kind="state", key="record", title="当前事实", subject=subject,
                  slot="record", value="provided", summary=row.fact, expires_at=row.valid_until),
            Asset(**scope, kind="policy", key="rule", title="现行制度",
                  summary=f"{row.rule} · {row.action or '暂停'}", requires=("record", "basis")),
        ]
        if not row.hold and row.action and row.basis:
            assets.append(_basis(row, scope))
        return WorkSnapshot.model_validate(dict(
            member=member, workflow=workflow, subject=subject, required=["progress", "rule"],
            revisions=dict(order=row.version, rules=row.rules,
                           grant=digest([profile.model_dump(mode="json"), self.source.endpoint,
                                         row.grant])),
            assets=assets,
        ))

    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in TOOLS or len(json.dumps(args, allow_nan=False).encode()) > MAX_REQUEST_SIZE:
            raise ValueError("Unknown tool or invalid request.")
        request = TOOLS[name][0].model_validate(args)
        packet: Packet
        if isinstance(request, GetContext):
            profile = self.source.profile
            if not self.source.member.allows(profile.workflow, request.subject):
                raise NotFoundError("Work unavailable.")
            run_id = uuid4().hex
            packet = self.session.pack(
                run_id=run_id, workflow=profile.workflow, subject=request.subject,
                goal="按当前岗位核对本单下一步，只读，不执行业务操作。",
                details=["basis"] if request.expand else [], budget=profile.budget,
            )
        else:
            run_id = request.run_id
            packet = self.session.resolve(run_id)
        if packet.status == "blocked":
            return dict(status="blocked", run_id=run_id, issues=list(packet.issues))
        return dict(status="ready", run_id=run_id, context=json.loads(packet.text),
                    bytes=packet.used, expanded=any(line.detailed for line in packet.trace))


def invoke(gateway: Gateway, name: str, args: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return guarded(lambda: gateway.call(name, args))
