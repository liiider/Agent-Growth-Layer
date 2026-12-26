"""A trusted host reloads a single step. Never import the case into the shared catalog."""

from collections.abc import Callable
from datetime import datetime

from server.core.context import assemble
from server.core.errors import ConflictError, NotFoundError
from server.models.context import ContextRequest, Member, Packet, Version, WorkSnapshot
from server.storage.events import digest

Reader = Callable[[Member, str, str], WorkSnapshot]


def read(reader: Reader, member: Member, workflow: str, subject: str) -> WorkSnapshot:
    if not member.allows(workflow, subject):
        raise PermissionError("Outside workspace grant.")
    try:
        snapshot = reader(member, workflow, subject)
        if not isinstance(snapshot, WorkSnapshot):
            raise ValueError("Expected a current snapshot.")
        work = WorkSnapshot.model_validate(snapshot.model_dump())
    except (PermissionError, NotFoundError):
        raise NotFoundError("Work unavailable.") from None
    except (OSError, ValueError):
        raise ConflictError("Current sources unavailable.") from None
    current = work.member
    if (
        (current.workspace, current.actor, current.role)
        != (member.workspace, member.actor, member.role)
        or (work.workflow, work.subject) != (workflow, subject)
        or not current.allows(workflow, subject)
    ):
        raise NotFoundError("Work unavailable.")
    return work


def compose(
    member: Member, query: ContextRequest, work: WorkSnapshot, now: datetime,
) -> Packet:
    """The host grant can only narrow the session. Hints cannot publish or replace a root."""
    rows: list[Version] = []
    details = tuple(dict.fromkeys((*work.originals, *query.details)))[:16]
    for a in work.assets:
        if (
            a.workflow != work.workflow or a.subject not in (None, work.subject)
            or not member.sees(a) or not work.member.sees(a) or a.kind == "memory"
            or (a.kind == "knowledge" and not a.slot and a.key not in details)
        ):
            continue
        # Observation time changes on every read. The source version must be stable.
        rows.append(Version(
            workspace=member.workspace, author=member.actor, at=now, asset=a,
            revision=digest([member.workspace, a.model_dump(mode="json")]),
        ))
    request = query.model_copy(update={
        "expand": False, "details": details,
        "risk": "high" if work.member.minimum_risk == "high" else query.risk,
    })
    packet = assemble(member, request, rows, now, {})
    if details != work.originals and (
        "budget" in packet.issues or not set(work.originals) <= set(packet.selected)
        or not set(work.required) <= set(packet.selected)
    ):
        # Optional expansions must not displace required material, even a standalone original.
        request = request.model_copy(update={"details": work.originals})
        mandatory = [v for v in rows if v.asset.kind != "knowledge" or v.asset.slot
                     or v.asset.key in work.originals]
        packet = assemble(member, request, mandatory, now, {})

    roots = {line.kind for line in packet.trace if line.included and line.key in work.required}
    issues = {reason.partition(":")[0] for reason in packet.issues}
    if not issues and (
        not {"policy", "task"} <= roots
        or not set(work.required) <= set(packet.selected)
        or not set(work.originals) <= {line.key for line in packet.trace if line.detailed}
    ):
        issues.add("missing")
    if issues:
        # Do not name a missing or restricted slot in user-facing diagnostics.
        return Packet(status="blocked", text="", used=0, full=0, budget=query.budget,
                      selected=(), tools=(), trace=(), issues=tuple(sorted(issues)))
    return packet
