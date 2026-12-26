"""Proof of the original candidate boundary and of separate review of each source."""

import json
import sqlite3

from pydantic import ValidationError

from server.core.errors import ConflictError, NotFoundError
from server.models.confirmation import (
    Claim,
    Confirmation,
    ReviewBatch,
    ReviewedSource,
    ReviewSuggestion,
    Shortlist,
)
from server.models.standard import ReviewIdentity, Scope
from server.storage.events import digest
from server.storage.sources import eligible_sources


def initialize(db: sqlite3.Connection) -> None:
    # The inbox uses the receipt digest as user_input. Do not index ordinary prompt text.
    db.execute(
        """CREATE INDEX IF NOT EXISTS source_receipt_lookup
           ON experiences(agent_id,domain,intent,user_input)
           WHERE agent_output='shortlist' AND instr(metadata, 'agl_confirmation')>0"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS source_shortlists (
               agent_id TEXT NOT NULL, domain TEXT NOT NULL, intent TEXT NOT NULL,
               run_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
               created_at TEXT DEFAULT CURRENT_TIMESTAMP,
               PRIMARY KEY (agent_id, domain, intent, run_id))"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS artifact_sources (
               agent_id TEXT NOT NULL, domain TEXT NOT NULL, intent TEXT NOT NULL,
               artifact TEXT NOT NULL, cognition_id TEXT NOT NULL REFERENCES cognitions(id),
               manifest TEXT NOT NULL,
               PRIMARY KEY (agent_id, domain, intent, artifact, cognition_id))"""
    )
    db.execute(
        """CREATE INDEX IF NOT EXISTS artifact_recall
           ON artifact_sources(agent_id,domain,intent,cognition_id,artifact)"""
    )


def record(db: sqlite3.Connection, item: Shortlist) -> None:
    db.execute(
        """INSERT INTO source_shortlists (agent_id,domain,intent,run_id,fingerprint)
           VALUES (?,?,?,?,?) ON CONFLICT(agent_id,domain,intent,run_id) DO NOTHING""",
        (*item.scope.key, item.run_id, item.fingerprint),
    )
    require(db, item.scope, item)


def require(db: sqlite3.Connection, scope: Scope, item: Shortlist) -> None:
    if scope != item.scope:
        raise ConflictError("Shortlist belongs to another workflow.")
    row = db.execute(
        """SELECT fingerprint FROM source_shortlists
           WHERE agent_id=? AND domain=? AND intent=? AND run_id=?""",
        (*scope.key, item.run_id),
    ).fetchone()
    if not row:
        raise NotFoundError("Unknown shortlist.")
    if row["fingerprint"] != item.fingerprint:
        raise ConflictError("A recorded shortlist cannot be changed.")


def reports(
    db: sqlite3.Connection, scope: Scope, item: Shortlist,
) -> list[tuple[Confirmation, str]]:
    require(db, scope, item)
    ids = [r["id"] for r in db.execute(
        """SELECT c.id FROM experiences x JOIN cognitions c ON c.experience_id=x.id
           WHERE x.agent_id=? AND x.domain=? AND x.intent=? AND x.user_input=?
           AND x.agent_output='shortlist' AND instr(x.metadata, 'agl_confirmation')>0
           ORDER BY c.rowid""", (*scope.key, item.fingerprint),
    )]
    current = eligible_sources(db, ids, scope.key)
    found = []
    for key in ids:
        if key not in current:
            continue
        row = current[key]
        metadata = json.loads(row["origin_metadata"])
        note = Claim.model_validate(metadata["agl_confirmation"])
        if (note.fingerprint != item.fingerprint or note.source not in item.candidates
                or note.missed != (note.source not in item.shown)
                or [note.evidence] != json.loads(row["origin_executions"])):
            raise ConflictError("Source confirmation no longer matches its proof.")
        report = Confirmation(**note.model_dump(), cognition_id=key)
        found.append((report, row["status"]))
    return found


def approved(
    db: sqlite3.Connection, scope: Scope, item: Shortlist, authorized: set[str],
) -> tuple[ReviewedSource, ...]:
    return _verified(db, item, authorized, reports(db, scope, item))


def _independent(reviewer: str, actor: str) -> bool:
    # Generic reviews also accept display names. Only canonical worker IDs count here.
    try:
        return ReviewIdentity(reviewer=reviewer).reviewer != actor
    except ValidationError:
        return False


def _verified(
    db: sqlite3.Connection, item: Shortlist, authorized: set[str],
    records: list[tuple[Confirmation, str]],
) -> tuple[ReviewedSource, ...]:
    result = {}
    for report, status in records:
        if report.source not in authorized or status != "verified":
            continue
        review = db.execute(
            """SELECT id,reviewer,decision,metadata,new_status FROM reviews
               WHERE object_type='cognition' AND object_id=? ORDER BY rowid DESC LIMIT 1""",
            (report.cognition_id,),
        ).fetchone()
        if (review and review["decision"] == "approve" and review["new_status"] == "verified"
                and _independent(review["reviewer"], item.actor)
                and json.loads(review["metadata"]) == report.approval):
            result.setdefault(report.source, ReviewedSource(
                **report.model_dump(), review_id=review["id"],
            ))
    return tuple(result.values())


def queue(
    db: sqlite3.Connection, scope: Scope, batch: ReviewBatch,
) -> tuple[ReviewSuggestion, ...]:
    result = []
    for task in batch.tasks:
        item = task.receipt
        records = reports(db, scope, item)
        if any(row.missed for row, _ in records):
            continue
        allowed = set(task.authorized)
        unseen = (task.scores.keys() & allowed).difference(item.shown)
        if not unseen or not _verified(db, item, allowed, records):
            continue
        candidate = min(unseen, key=lambda d: (-task.scores[d], d))
        result.append(ReviewSuggestion(
            run_id=item.run_id, actor=item.actor, role=item.role,
            source=candidate, score=task.scores[candidate], model=task.model,
        ))
    result.sort(key=lambda row: (-row.score, digest(["review-task", row.run_id])))
    return tuple(result[:batch.limit])
