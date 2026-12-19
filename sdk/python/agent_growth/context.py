"""One host-bound, revocable context workspace. This SDK never executes tools."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from server.core.context import assemble
from server.core.errors import ConflictError, NotFoundError
from server.models.context import (
    Asset,
    ChangeInfo,
    ContextRequest,
    Delivery,
    Member,
    Packet,
    Risk,
    RunInfo,
    Saved,
    Ticket,
    Version,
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
    def __init__(self, database: Path, timeout: float, member: Member):
        self.member = member
        self._store = Store(database, timeout, member)

    def _may_edit(self, asset: Asset) -> None:
        personal = (asset.owner == self.member.actor and asset.roles == (self.member.role,))
        if not self.member.sees(asset) or not (personal or self.member.manage):
            raise PermissionError("Source outside publication grant.")

    def publish(
        self, asset: Asset | dict[str, Any], *, expected_revision: str | None = None,
    ) -> Version:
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
            if not self._store.visible(db, revision):
                return ()
            return tuple(self._store.runs(db, revision))

    def _owned(self, db: sqlite3.Connection, run_id: str) -> Saved:
        old = self._store.run(db, _Id(value=run_id).value)
        if not old or not self._store.operator(old.info) or not self.member.allows(
            old.info.workflow, old.info.subject,
        ):
            raise NotFoundError("Run unavailable.")
        return old

    def _compose(
        self, db: sqlite3.Connection, query: ContextRequest, now: datetime,
        usage: dict[str, int],
    ) -> Packet:
        rows = self._store.current(db, query.workflow, query.subject)
        return assemble(self.member, query, rows, now, usage)

    def _recheck(self, db: sqlite3.Connection, old: Saved) -> Packet:
        packet = self._compose(db, old.request, _now(), old.usage)
        if _stamp(packet) != old.stamp:
            raise ConflictError("Context changed. Start a new run.")
        return packet

    def resolve(self, run_id: str) -> Packet:
        with self._store.transaction() as db:
            return self._recheck(db, self._owned(db, run_id))

    def _issue(
        self, db: sqlite3.Connection, query: ContextRequest, transfer: str | None = None,
    ) -> Packet:
        if not self.member.allows(query.workflow, query.subject):
            raise PermissionError("Outside workspace grant.")
        old = self._store.run(db, query.run_id)
        if old:
            if (
                not self._store.operator(old.info) or old.request != query
                or old.info.transfer_id != transfer
            ):
                raise ConflictError("Run ID in use.")
            return self._recheck(db, old)
        now = _now()
        usage: dict[str, int] = {}
        packet = self._compose(db, query, now, usage)
        info = RunInfo(
            run_id=query.run_id, actor=self.member.actor, role=self.member.role, at=now,
            subject=query.subject, workflow=query.workflow, transfer_id=transfer,
            risk=max((self.member.minimum_risk, query.risk), key=_RISKS.index),
            status=packet.status, used=packet.used, full=packet.full, budget=packet.budget,
        )
        self._store.save(db, Saved(
            info=info, request=query, references=_references(packet), usage=usage,
            stamp=_stamp(packet),
        ))
        return packet

    def pack(self, **values: Any) -> Packet:
        query = ContextRequest.model_validate(values)
        with self._store.transaction(write=True) as db:
            return self._issue(db, query)

    def runs(self) -> tuple[RunInfo, ...]:
        with self._store.transaction() as db:
            return tuple(self._store.runs(db))

    def send(self, **values: Any) -> Ticket:
        address = Delivery.model_validate(values)
        with self._store.transaction(write=True) as db:
            old = self._owned(db, address.run_id)
            if self._recheck(db, old).status != "ready":
                raise ConflictError("No ready context.")
            previous = self._store.ticket(db, address.transfer_id)
            ticket = Ticket(
                **address.model_dump(), sender=self.member.actor, risk=old.info.risk,
                workflow=old.info.workflow, subject=old.info.subject,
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
            return tuple(self._store.inbox(db))

    def accept(self, transfer_id: str, **values: Any) -> Packet:
        if values.keys() - {"run_id", "goal", "budget", "expand", "details"}:
            raise ValueError("Cannot override a transfer's scope.")
        with self._store.transaction(write=True) as db:
            ticket = self._store.ticket(db, _Id(value=transfer_id).value)
            if (
                not ticket or ticket.recipient != self.member.actor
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
