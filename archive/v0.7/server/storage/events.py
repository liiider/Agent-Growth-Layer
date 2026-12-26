"""Scoped, durable idempotency. Read and save a receipt inside the business transaction."""

import hashlib
import json
import sqlite3
from typing import Any, Protocol

from server.core.errors import ConflictError
from server.models.tracking import EventRequest


class Scope(Protocol):
    agent_id: str
    domain: str
    intent: str


def scope_of(value: Scope) -> tuple[str, str, str]:
    return value.agent_id, value.domain, value.intent


def digest(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class Receipt:
    def __init__(
        self,
        db: sqlite3.Connection,
        scope: Scope,
        operation: str,
        request: EventRequest,
        *,
        run_id: str | None = None,
    ) -> None:
        self.db = db
        self.replay: str | None = None
        # The '$' namespace is unavailable to explicit client event IDs.
        event_id = request.event_id or (f"${operation}:{run_id}" if run_id else None)
        self.key = (*scope_of(scope), event_id)
        if event_id is None:
            return
        self.digest = digest([operation, request.model_dump(mode="json")])
        row = db.execute(
            """SELECT digest, result FROM event_receipts
               WHERE agent_id = ? AND domain = ? AND intent = ? AND event_id = ?""",
            self.key,
        ).fetchone()
        if row is not None:
            if row["digest"] != self.digest:
                raise ConflictError("Event ID already used for a different request.")
            self.replay = row["result"]

    def save(self, result: str) -> None:
        if self.key[-1] is not None:
            self.db.execute(
                """INSERT INTO event_receipts (agent_id, domain, intent, event_id, digest, result)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (*self.key, self.digest, result),
            )

    def complete(self, pending: str, result: str) -> None:
        if self.key[-1] is None:
            return
        updated = self.db.execute(
            """UPDATE event_receipts SET result = ?
               WHERE agent_id = ? AND domain = ? AND intent = ? AND event_id = ?
               AND digest = ? AND result = ?""",
            (result, *self.key, self.digest, pending),
        )
        if not updated.rowcount:
            raise ConflictError("This event is no longer pending.")
