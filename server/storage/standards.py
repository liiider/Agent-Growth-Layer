"""Append-only local publications and decision receipts. Opt-in additive schema."""

import json
import sqlite3
from typing import Any

import yaml

from server.core.errors import ConflictError, NotFoundError
from server.core.standards import decide
from server.models.standard import Decision, Proposal, Request, Scope
from server.storage.events import digest
from server.storage.standard_proof import approved


def initialize(db: sqlite3.Connection) -> None:
    db.execute(
        """CREATE TABLE IF NOT EXISTS standard_publications (
          seq INTEGER PRIMARY KEY, agent_id TEXT NOT NULL, domain TEXT NOT NULL,
          intent TEXT NOT NULL, revision TEXT NOT NULL UNIQUE, previous TEXT,
          definition TEXT NOT NULL, review_id TEXT NOT NULL REFERENCES reviews(id),
          exam_id TEXT NOT NULL REFERENCES exams(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )"""
    )
    db.execute(
        """CREATE INDEX IF NOT EXISTS standards_scope
           ON standard_publications(agent_id, domain, intent, seq DESC)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS standard_decisions (
          agent_id TEXT NOT NULL, domain TEXT NOT NULL, intent TEXT NOT NULL, run_id TEXT NOT NULL,
          role TEXT NOT NULL, request_digest TEXT NOT NULL,
          revision TEXT REFERENCES standard_publications(revision),
          result TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (agent_id, domain, intent, run_id)
        )"""
    )


def latest(db: sqlite3.Connection, scope: Scope) -> sqlite3.Row | None:
    return db.execute(
        """SELECT revision, definition, review_id, exam_id FROM standard_publications
           WHERE agent_id=? AND domain=? AND intent=? ORDER BY seq DESC LIMIT 1""",
        scope.key,
    ).fetchone()


def activate(
    db: sqlite3.Connection, scope: Scope, draft: Proposal, review_id: str, previous: str | None,
) -> str:
    exam_id = approved(db, scope, draft, review_id)
    old = latest(db, scope)
    current = old["revision"] if old else None
    if old and draft.revision == current and old["review_id"] == review_id:
        return draft.revision
    if previous != current or db.execute(
        "SELECT 1 FROM standard_publications WHERE revision=?", (draft.revision,)
    ).fetchone():
        raise ConflictError("Another publication intervened or this revision was superseded.")
    db.execute(
        """INSERT INTO standard_publications
           (agent_id,domain,intent,revision,previous,definition,review_id,exam_id)
           VALUES (?,?,?,?,?,?,?,?)""",
        (*scope.key, draft.revision, previous, draft.model_dump_json(), review_id, exam_id),
    )
    return draft.revision


def _active(db: sqlite3.Connection, scope: Scope) -> Proposal | None:
    row = latest(db, scope)
    if row is None:
        return None
    try:
        draft = Proposal.model_validate_json(row["definition"])
        if (draft.revision == row["revision"]
                and approved(db, scope, draft, row["review_id"]) == row["exam_id"]):
            return draft
    except (NotFoundError, ConflictError, ValueError, TypeError, KeyError, yaml.YAMLError):
        # A revoked, corrupt or mismatched revision never falls back to an older one.
        return None
    return None


def record(db: sqlite3.Connection, scope: Scope, request: Request) -> Decision:
    decision = decide(_active(db, scope), request)
    key = (*scope.key, request.run_id)
    stamp = digest(request.model_dump(mode="json"))
    row = db.execute(
        """SELECT request_digest, result FROM standard_decisions
           WHERE agent_id=? AND domain=? AND intent=? AND run_id=?""", key,
    ).fetchone()
    if row is not None:
        if row["request_digest"] != stamp or row["result"] != decision.model_dump_json():
            raise ConflictError("Run input or current eligibility changed. Use a new run ID.")
        return decision
    db.execute(
        """INSERT INTO standard_decisions
           (agent_id,domain,intent,run_id,role,request_digest,revision,result)
           VALUES (?,?,?,?,?,?,?,?)""",
        (*key, request.role, stamp, decision.revision, decision.model_dump_json()),
    )
    return decision


def trace(db: sqlite3.Connection, scope: Scope, run_id: str) -> dict[str, Any]:
    row = db.execute(
        """SELECT d.result, d.role, d.created_at, p.definition, p.review_id, p.exam_id
           FROM standard_decisions d LEFT JOIN standard_publications p
           ON p.revision=d.revision AND p.agent_id=d.agent_id AND p.domain=d.domain
           AND p.intent=d.intent
           WHERE d.agent_id=? AND d.domain=? AND d.intent=? AND d.run_id=?""",
        (*scope.key, run_id),
    ).fetchone()
    if not row:
        raise NotFoundError("Decision not found in this workflow.")
    data = {**json.loads(row["result"]), "role": row["role"], "created_at": row["created_at"]}
    if row["definition"]:
        draft = Proposal.model_validate_json(row["definition"])
        if draft.scope != scope or draft.revision != data["revision"]:
            raise ConflictError("Historical publication is inconsistent.")
        data.update(skill_id=draft.skill_id, version=draft.version, review_id=row["review_id"],
                    exam_id=row["exam_id"], sources=[r.cognition_id for r in draft.examples])
    return data
