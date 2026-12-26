"""One host-bound, revocable context workspace. This SDK never executes tools."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from server.core import live_context
from server.core.context import assemble
from server.core.errors import ConflictError, NotFoundError
from server.models.context import (
    Adoption,
    Asset,
    ChangeInfo,
    ContextRequest,
    Delivery,
    Member,
    Outcome,
    Packet,
    Risk,
    RunInfo,
    Saved,
    Ticket,
    Version,
    WorkEvent,
    WorkSnapshot,
)
from server.models.standard import Code, Record, RevisionKey
from server.models.tracking import Identifier
from server.storage.context import Store
from server.storage.events import digest

_RISKS: tuple[Risk, ...] = ("low", "medium", "high")


class _Id(Record):
    value: Identifier


class _Key(Record):
    value: Code


def _now() -> datetime:
    return datetime.now(UTC)


def _scope(asset: Asset) -> tuple[object, ...]:
    return (asset.workflow, asset.subject, asset.kind, asset.owner, sorted(asset.roles))


def _references(packet: Packet) -> dict[str, str]:
    return {line.key: line.revision for line in packet.trace if line.included}


def _stamp(packet: Packet) -> str:
    return digest([packet.status, packet.text, packet.issues, _references(packet)])


class ContextWorkspace:
    def __init__(
        self, database: Path, timeout: float, member: Member,
        reader: live_context.Reader | None = None,
    ):
        self.member = member
        self._reader = reader
        self._store = Store(database, timeout, member)

    def _local_only(self) -> None:
        if self._reader is not None:
            raise PermissionError("Use the authorized source system for live work.")

    def _visible(self, info: RunInfo | Ticket) -> bool:
        if info.live != (self._reader is not None):
            return False
        if self._reader is not None:
            try:
                current = live_context.read(self._reader, self.member, info.workflow, info.subject)
            except NotFoundError:
                return False
            if self.member.manage and not current.member.manage:
                return False
        return True

    def _may_edit(self, asset: Asset) -> None:
        personal = (asset.owner == self.member.actor and asset.roles == (self.member.role,))
        if not self.member.sees(asset) or not (personal or self.member.manage):
            raise PermissionError("Source outside publication grant.")

    def publish(
        self, asset: Asset | dict[str, Any], *, expected_revision: str | None = None,
    ) -> Version:
        self._local_only()
        item = Asset.model_validate(asset.model_dump() if isinstance(asset, Asset) else asset)
        self._may_edit(item)
        if expected_revision is not None:
            RevisionKey(revision=expected_revision)
        with self._store.transaction(write=True) as db:
            old = next(self._store.versions(db, item.key), None)
            if (old.revision if old else None) != expected_revision or (
                old and _scope(old.asset) != _scope(item)
            ):
                raise ConflictError("Source or scope changed.")
            version = Version.make(
                self.member.workspace, self.member.actor, item, _now(), expected_revision,
            )
            self._store.append(db, version)
            return version

    def withdraw(self, key: str, revision: str, reason: str) -> Version:
        self._local_only()
        RevisionKey(revision=revision)
        with self._store.transaction(write=True) as db:
            old = next(self._store.versions(db, _Key(value=key).value), None)
            if not old or not self.member.sees(old.asset):
                raise NotFoundError("Source unavailable.")
            self._may_edit(old.asset)
            if old.withdrawn or revision != old.revision:
                raise ConflictError("Source changed.")
            version = Version.make(
                self.member.workspace, self.member.actor, old.asset, _now(), revision, reason,
            )
            self._store.append(db, version)
            return version

    def catalog(self) -> tuple[Version, ...]:
        self._local_only()
        with self._store.transaction() as db:
            rows = [v for v in self._store.current(db) if not v.withdrawn]
            visible = {v.asset.key for v in rows}
            # A link name can itself disclose a restricted document.
            return tuple(
                v.model_copy(update={"asset": v.asset.model_copy(update={
                    "links": tuple(key for key in v.asset.links if key in visible),
                })}) for v in rows
            )

    def history(self, key: str) -> tuple[ChangeInfo, ...]:
        self._local_only()
        with self._store.transaction() as db:
            return tuple(
                ChangeInfo(key=v.asset.key, revision=v.revision, previous=v.previous, at=v.at,
                           author=v.author, reason=v.withdrawn)
                for v in self._store.versions(db, _Key(value=key).value)
                if self.member.sees(v.asset)
            )

    def affected(self, revision: str) -> tuple[RunInfo, ...]:
        if not self.member.manage:
            raise PermissionError("Manager required.")
        with self._store.transaction() as db:
            RevisionKey(revision=revision)
            if self._reader is None and not self._store.visible(db, revision):
                return ()
            return tuple(r for r in self._store.runs(db, revision) if self._visible(r))

    def _owned(self, db: sqlite3.Connection, run_id: str) -> Saved:
        old = self._store.run(db, _Id(value=run_id).value)
        if (not old or not self._store.operator(old.info)
                or old.info.live != (self._reader is not None)
                or not self.member.allows(old.info.workflow, old.info.subject)):
            raise NotFoundError("Run unavailable.")
        return old

    def _compose(
        self, db: sqlite3.Connection, query: ContextRequest, now: datetime,
        usage: dict[str, int],
    ) -> tuple[Packet, WorkSnapshot | None]:
        if self._reader is not None:
            work = live_context.read(self._reader, self.member, query.workflow, query.subject)
            return live_context.compose(self.member, query, work, _now()), work
        rows = self._store.current(db, query.workflow, query.subject)
        return assemble(self.member, query, rows, now, usage), None

    def _recheck(
        self, db: sqlite3.Connection, old: Saved,
    ) -> tuple[Packet, WorkSnapshot | None]:
        packet, work = self._compose(db, old.request, _now(), old.usage)
        # The reader reevaluates the complete current rules. An unrelated edit can leave
        # all applicable versions unchanged. Adoption still fences on the new rules version.
        changed = work is not None and (
            not old.revisions or work.revisions.order != old.revisions.order
            or work.revisions.grant != old.revisions.grant
            or _RISKS.index(work.member.minimum_risk) > _RISKS.index(old.info.risk)
            or _RISKS.index(self.member.minimum_risk) > _RISKS.index(old.info.risk)
        )
        if changed or _stamp(packet) != old.stamp:
            raise ConflictError("Context changed. Start a new run.")
        return packet, work

    def resolve(self, run_id: str) -> Packet:
        with self._store.transaction() as db:
            return self._recheck(db, self._owned(db, run_id))[0]

    def _issue(
        self, db: sqlite3.Connection, query: ContextRequest, transfer: str | None = None,
    ) -> Packet:
        if not self.member.allows(query.workflow, query.subject):
            raise PermissionError("Outside workspace grant.")
        old = self._store.run(db, query.run_id)
        if old:
            if (
                not self._store.operator(old.info) or old.request != query
                or old.info.live != (self._reader is not None)
                or old.info.transfer_id != transfer
            ):
                raise ConflictError("Run ID in use.")
            return self._recheck(db, old)[0]
        now = _now()
        usage: dict[str, int] = {}
        packet, work = self._compose(db, query, now, usage)
        risks = (self.member.minimum_risk, query.risk, work.member.minimum_risk if work else "low")
        info = RunInfo(
            run_id=query.run_id, actor=self.member.actor, role=self.member.role, at=now,
            subject=query.subject, workflow=query.workflow, transfer_id=transfer,
            risk=max(risks, key=_RISKS.index), live=work is not None,
            status=packet.status, used=packet.used, full=packet.full, budget=packet.budget,
        )
        self._store.save(db, Saved(
            info=info, request=query, references=_references(packet), usage=usage,
            stamp=_stamp(packet), revisions=work.revisions if work else None,
        ))
        return packet

    def pack(self, **values: Any) -> Packet:
        query = ContextRequest.model_validate(values)
        with self._store.transaction(write=True) as db:
            return self._issue(db, query)

    def runs(self) -> tuple[RunInfo, ...]:
        with self._store.transaction() as db:
            return tuple(r for r in self._store.runs(db) if self._visible(r))

    def send(self, **values: Any) -> Ticket:
        address = Delivery.model_validate(values)
        with self._store.transaction(write=True) as db:
            old = self._owned(db, address.run_id)
            if self._recheck(db, old)[0].status != "ready":
                raise ConflictError("No ready context.")
            previous = self._store.ticket(db, address.transfer_id)
            ticket = Ticket(
                **address.model_dump(), sender=self.member.actor, risk=old.info.risk,
                workflow=old.info.workflow, subject=old.info.subject, live=old.info.live,
                at=previous.at if previous else _now(),
            )
            if previous:
                if ticket != previous:
                    raise ConflictError("Transfer ID in use.")
                return previous
            self._store.send(db, ticket)
            return ticket

    def inbox(self) -> tuple[Ticket, ...]:
        with self._store.transaction() as db:
            return tuple(t for t in self._store.inbox(db) if self._visible(t))

    def accept(self, transfer_id: str, **values: Any) -> Packet:
        if values.keys() - {"run_id", "goal", "budget", "expand", "details"}:
            raise ValueError("Cannot override a transfer's scope.")
        with self._store.transaction(write=True) as db:
            ticket = self._store.ticket(db, _Id(value=transfer_id).value)
            if (
                not ticket or ticket.recipient != self.member.actor
                or ticket.live != (self._reader is not None)
                or ticket.role != self.member.role
                or not self.member.allows(ticket.workflow, ticket.subject)
            ):
                raise NotFoundError("Transfer unavailable.")
            request = ContextRequest.model_validate({
                **values, "workflow": ticket.workflow,
                "subject": ticket.subject, "risk": ticket.risk,
            })
            if self._store.delivered(db, transfer_id) not in (None, request.run_id):
                raise ConflictError("Transfer already delivered.")
            return self._issue(db, request, transfer_id)

    def adopt(self, run_id: str, *, decision: str, sources: list[str]) -> Adoption:
        """Recheck now. The host must still compare all three versions at commit."""
        with self._store.transaction(write=True) as db:
            old = self._owned(db, run_id)
            packet, work = self._recheck(db, old)
            if not work or packet.status != "ready":
                raise ConflictError("A ready live step is required.")
            if (not isinstance(sources, list) or not sources
                    or not all(isinstance(k, str) and k in old.references for k in sources)
                    or len(set(sources)) != len(sources)):
                raise ConflictError("Choose distinct sources from the issued packet.")
            expiry = min((a.expires_at for a in work.assets
                          if a.key in old.references and a.expires_at), default=None)
            choice = Adoption(
                workspace=self.member.workspace, actor=self.member.actor, role=self.member.role,
                run_id=run_id, workflow=old.info.workflow, subject=old.info.subject,
                decision=decision, references={k: old.references[k] for k in sources},
                revisions=work.revisions, expires_at=expiry,
            )
            self._store.adopt(db, old, choice)
            return choice

    def _history_run(self, db: sqlite3.Connection, run_id: str, *, witness: bool = False) -> Saved:
        saved = self._store.run(db, _Id(value=run_id).value)
        if not saved or self._reader is None or not saved.info.live:
            raise NotFoundError("Run unavailable.")
        info = saved.info
        if not self.member.allows(info.workflow, info.subject):
            raise NotFoundError("Run unavailable.")
        live = live_context.read(self._reader, self.member, info.workflow, info.subject)
        if witness:
            if not self.member.attest or not live.member.attest or info.actor == self.member.actor:
                raise PermissionError("An independent host witness is required.")
        elif not (self._store.operator(info) or (self.member.manage and live.member.manage)):
            raise NotFoundError("Run unavailable.")
        return saved

    def attest(self, **values: Any) -> Outcome:
        """Append a host-verified event, never a score or a new policy."""
        event = WorkEvent.model_validate({**values, "witness": self.member.actor})
        with self._store.transaction(write=True) as db:
            saved = self._history_run(db, event.run_id, witness=True)
            if (event.workflow, event.subject) != (saved.info.workflow, saved.info.subject):
                raise NotFoundError("Run unavailable.")
            self._store.attest(db, saved, event)
            return self._store.outcome(db, saved)

    def outcome(self, run_id: str) -> Outcome:
        with self._store.transaction() as db:
            return self._store.outcome(db, self._history_run(db, run_id))

    def _open_work(self, workflow: str) -> list[Outcome]:
        if not self.member.manage or self._reader is None:
            raise PermissionError("Live manager required.")
        with self._store.transaction() as db:
            superseded = self._store.superseded(db, workflow)
            result: list[Outcome] = []
            for info in self._store.runs(db, workflow=workflow):
                if not info.live:
                    continue
                saved = self._store.run(db, info.run_id)
                if saved:
                    state = self._store.outcome(db, saved)
                    # Handoff closes an unclaimed attempt. An adopted decision can be reversed
                    # or returned after other people have already taken over this case.
                    if info.run_id in superseded and not state.adoption:
                        continue
                    if state.status != "accepted" and self._visible(info):
                        result.append(state)
            return result

    def pending(self, workflow: str) -> tuple[RunInfo, ...]:
        """Find open work even when the new rule has no references in past runs."""
        return tuple(state.info for state in self._open_work(workflow))

    def review_queue(self, workflow: str) -> tuple[Outcome, ...]:
        """The original owner reviews exceptions. This never activates a rule."""
        return tuple(
            state for state in self._open_work(workflow)
            if state.status in {"returned", "reversed", "disputed"}
        )
