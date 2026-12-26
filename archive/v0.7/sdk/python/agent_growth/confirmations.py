"""Local collection of reviewed evidence feedback for a host's own ranking pipeline."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection
from typing import Any, Protocol

from pydantic import TypeAdapter

from server.core.errors import ConflictError
from server.models.confirmation import (
    Artifact,
    Claim,
    Confirmation,
    ConfirmationApproval,
    ReviewBatch,
    ReviewedSource,
    ReviewSuggestion,
    Shortlist,
    SourceKey,
)
from server.models.standard import Scope
from server.models.tracking import Identifier
from server.storage import artifact_sources, confirmations
from server.storage.events import digest
from server.storage.sqlite import busy_timeout, connect

__all__ = ["Confirmation", "EvidenceInbox", "ReviewedSource", "ReviewSuggestion", "Shortlist"]


class _ReviewEngine(Protocol):
    database: Path
    timeout: float

    def learn(self, **values: Any) -> dict[str, Any]: ...
    def review(self, **values: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class EvidenceInbox:
    """The trusted host supplies actual identities, permissions and opaque document IDs."""

    engine: _ReviewEngine
    scope: Scope

    def __post_init__(self) -> None:
        with self._open(write=True) as db:
            confirmations.initialize(db)

    @contextmanager
    def _open(self, *, write: bool = False) -> Iterator[Connection]:
        with busy_timeout(self.engine.timeout), connect(
            f"sqlite:///{self.engine.database}", write=write,
        ) as db:
            if not write:
                db.execute("BEGIN")
            yield db

    def record(self, **values: Any) -> Shortlist:
        """Commit the original authorized list before accepting feedback. Keep the receipt."""
        if "scope" in values:
            raise ValueError("The inbox already identifies this workflow.")
        item = Shortlist.model_validate({**values, "scope": self.scope})
        with self._open(write=True) as db:
            confirmations.record(db, item)
        return item

    def confirm(
        self, receipt: Shortlist, *, actor: str, source: str, evidence: str,
    ) -> Confirmation:
        """Report one useful reference. The first submission binds its execution reference."""
        with self._open() as db:
            confirmations.require(db, self.scope, receipt)
        if receipt.actor != actor or source not in receipt.candidates:
            raise ConflictError("Only the original actor may confirm an authorized candidate.")
        claim = Claim(fingerprint=receipt.fingerprint, source=source, evidence=evidence,
                      missed=source not in receipt.shown)
        result = self.engine.learn(
            **self.scope.model_dump(), event_id="source." + digest([receipt.fingerprint, source]),
            user_input=receipt.fingerprint, agent_output="shortlist",
            feedback="source confirmation",
            result_status="corrected" if claim.missed else "success",
            execution_refs=[evidence], risk_level=receipt.risk_level,
            metadata={"agl_confirmation": claim.model_dump()},
        )
        if result["extraction_status"] != "succeeded" or len(result["cognition_ids"]) != 1:
            raise ConflictError("Missing source confirmation.")
        return Confirmation(**claim.model_dump(), cognition_id=result["cognition_ids"][0])

    def pending(self, receipt: Shortlist) -> tuple[Confirmation, ...]:
        """Show the local owner outstanding reports for this run."""
        with self._open() as db:
            rows = confirmations.reports(db, self.scope, receipt)
        return tuple(row for row, status in rows if status == "candidate")

    def approve(
        self, receipt: Shortlist, report: Confirmation, *, reviewer: str, event_id: str,
    ) -> str:
        """Record a distinct human's review of the evidence supplied by the host."""
        approval = ConfirmationApproval(reviewer=reviewer, event_id=event_id)
        if receipt.actor == approval.reviewer:
            raise ConflictError("Review requires an independent person.")
        with self._open() as db:
            if not any(report == row for row, _ in confirmations.reports(db, self.scope, receipt)):
                raise ConflictError("The report is no longer available.")
        result = self.engine.review(
            object_type="cognition", object_id=report.cognition_id, decision="approve",
            **approval.model_dump(), metadata=report.approval,
        )
        return result["review_id"]

    def approved(self, receipt: Shortlist, *, authorized: list[str]) -> tuple[ReviewedSource, ...]:
        """Intersect reviewed feedback with the host's current permission to use each source."""
        allowed = TypeAdapter(list[Identifier]).validate_python(authorized)
        with self._open() as db:
            return confirmations.approved(db, self.scope, receipt, set(allowed))

    def review_queue(
        self, tasks: list[dict[str, Any]], *, limit: int = 50,
    ) -> tuple[ReviewSuggestion, ...]:
        """Rank one authorized, unseen document per original worker and task for review."""
        batch = ReviewBatch.model_validate({"tasks": tasks, "limit": limit})
        with self._open() as db:
            return confirmations.queue(db, self.scope, batch)

    def register_artifact(self, revision: str, *, dependencies: list[dict[str, Any]]) -> str:
        """Bind the host's model digest to the exact approved feedback it used."""
        item = Artifact.model_validate({"revision": revision, "dependencies": dependencies})
        with self._open(write=True) as db:
            return artifact_sources.register(db, self.scope, item)

    def artifact_current(self, revision: str, *, dependencies: list[dict[str, Any]]) -> bool:
        """Recheck every approval and the host's current source permissions as one snapshot."""
        item = Artifact.model_validate({"revision": revision, "dependencies": dependencies})
        with self._open() as db:
            return artifact_sources.current(db, self.scope, item)

    def affected_artifacts(self, cognition_id: str) -> tuple[str, ...]:
        """Find scoped artifacts that used this label, including after a withdrawal."""
        key = SourceKey(cognition_id=cognition_id)
        with self._open() as db:
            return artifact_sources.affected(db, self.scope, key.cognition_id)
