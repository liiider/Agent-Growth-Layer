"""Append-only local publications and decision receipts. Opt-in additive schema."""

import sqlite3
from typing import Any

import yaml

from server.core.errors import ConflictError, NotFoundError
from server.core.standards import decide
from server.models.standard import (
    ChangeSet,
    Contribution,
    Decision,
    FactRequirement,
    HistoricalDecision,
    HistoryQuery,
    Origin,
    Proposal,
    ReceiptPage,
    Request,
    Scope,
)
from server.storage import standard_feedback
from server.storage.events import digest
from server.storage.standard_proof import approved, receipt, verify_origin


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
    db.execute(
        """CREATE INDEX IF NOT EXISTS decisions_revision
           ON standard_decisions(agent_id,domain,intent,revision)"""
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
    linked = [item for item in draft.examples if item.origin]
    if linked:
        prior = _active(db, scope)
        if not prior:
            raise ConflictError("Reconfirm corrections against the current publication.")
        standard_feedback.check_feedback(db, prior, draft)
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


def pending(db: sqlite3.Connection, scope: Scope) -> ChangeSet | None:
    active = _active(db, scope)
    return standard_feedback.collect(db, active) if active else None


def requirement(
    db: sqlite3.Connection, scope: Scope, request: Request,
) -> FactRequirement | None:
    draft = _active(db, scope)
    if (not draft or not draft.require_role_exams or request.role not in draft.roles
            or request.risk_level == "high"
            or not any(row.correction in request.allowed_actions for row in draft.examples)):
        return None
    return FactRequirement(field=draft.field, revision=draft.revision)


def replacement(
    db: sqlite3.Connection, scope: Scope, report: ChangeSet,
) -> tuple[list[str], list[str], bool]:
    active = _active(db, scope)
    if not active or standard_feedback.collect(db, active) != report:
        raise ConflictError("The feedback or active revision changed. Refresh before proposing.")
    ids = standard_feedback.successor(active, report)
    return ids, list(active.roles), active.require_role_exams


def correction(
    db: sqlite3.Connection, scope: Scope, request: Request, action: str, evidence: str,
) -> Contribution:
    original = receipt(db, scope, request)
    if not original:
        raise NotFoundError("A previous decision is required for feedback.")
    active = _active(db, scope)
    if (not active or not original.action or request.risk_level == "high"
            or original != decide(active, request)):
        raise ConflictError("No active recommendation for this request.")
    value = request.facts.get(active.field)
    if not value or any(row.evidence == evidence for row in active.examples):
        raise ConflictError("Correction requires new evidence for a known state.")
    item = Contribution(
        field=active.field, value=value, observed=original.action, correction=action,
        contributor=request.actor, evidence=evidence, origin=Origin(
            run_id=request.run_id, revision=active.revision, role=request.role,
            allowed_actions=request.allowed_actions, risk_level=request.risk_level,
        ),
    )
    verify_origin(db, scope, item)
    return item


def record_many(
    db: sqlite3.Connection, scope: Scope, requests: list[Request],
    *, expected_revision: str | None = None,
) -> list[Decision]:
    # BEGIN IMMEDIATE pins the publication until every receipt is committed or rolled back.
    active = _active(db, scope)
    if expected_revision is not None and (not active or active.revision != expected_revision):
        raise ConflictError("The expected standard changed or is no longer available.")
    return [_record(db, scope, job, decide(active, job)) for job in requests]


def _record(
    db: sqlite3.Connection, scope: Scope, request: Request, decision: Decision,
) -> Decision:
    old = receipt(db, scope, request)
    if old is not None:
        if old != decision:
            raise ConflictError("Current eligibility changed. Use a new run ID.")
        return decision
    key = (*scope.key, request.run_id)
    stamp = digest(request.model_dump(mode="json"))
    db.execute(
        """INSERT INTO standard_decisions
           (agent_id,domain,intent,run_id,role,request_digest,revision,result)
           VALUES (?,?,?,?,?,?,?,?)""",
        (*key, request.role, stamp, decision.revision, decision.model_dump_json()),
    )
    return decision


def _check_history(decision: Decision, role: str, draft: Proposal) -> None:
    known = decision.reason == "matched" and decision.action in {
        example.correction for example in draft.examples
    }
    unknown = decision.reason == "unknown" and decision.action is None
    if (decision.revision != draft.revision or role not in draft.roles
            or not (known or unknown)):
        raise ConflictError("Receipt does not agree with its historical publication.")


def receipts(db: sqlite3.Connection, scope: Scope, query: HistoryQuery) -> ReceiptPage:
    key = (*scope.key, query.revision)
    version = db.execute(
        """SELECT definition FROM standard_publications
           WHERE agent_id=? AND domain=? AND intent=? AND revision=?""", key,
    ).fetchone()
    if not version:
        raise NotFoundError("No such publication in this workflow.")
    draft = Proposal.model_validate_json(version["definition"])
    if draft.scope != scope or draft.revision != query.revision:
        raise ConflictError("Historical publication is inconsistent.")
    offset = 0
    if query.after is not None:
        cursor = db.execute(
            """SELECT rowid FROM standard_decisions WHERE agent_id=? AND domain=?
               AND intent=? AND revision=? AND run_id=?""", (*key, query.after),
        ).fetchone()
        if not cursor:
            raise NotFoundError("Unknown cursor for this publication.")
        offset = cursor[0]
    rows = db.execute(
        """SELECT run_id,role,result,created_at FROM standard_decisions
           WHERE agent_id=? AND domain=? AND intent=? AND revision=? AND rowid>?
           ORDER BY rowid LIMIT ?""", (*key, offset, query.limit + 1),
    ).fetchall()
    items = []
    for row in rows[:query.limit]:
        result = Decision.model_validate_json(row["result"])
        _check_history(result, row["role"], draft)
        if row["run_id"] != result.run_id:
            raise ConflictError("Historical run identifier changed.")
        items.append(HistoricalDecision(
            **result.model_dump(), role=row["role"], created_at=row["created_at"],
        ))
    after = items[-1].run_id if len(rows) > query.limit else None
    return ReceiptPage(items=tuple(items), next_after=after)


def trace(db: sqlite3.Connection, scope: Scope, run_id: str) -> dict[str, Any]:
    row = db.execute(
        """SELECT d.result, d.revision, d.role, d.created_at, p.definition, p.review_id, p.exam_id
           FROM standard_decisions d LEFT JOIN standard_publications p
           ON p.revision=d.revision AND p.agent_id=d.agent_id AND p.domain=d.domain
           AND p.intent=d.intent
           WHERE d.agent_id=? AND d.domain=? AND d.intent=? AND d.run_id=?""",
        (*scope.key, run_id),
    ).fetchone()
    if not row:
        raise NotFoundError("Decision not found in this workflow.")
    result = Decision.model_validate_json(row["result"])
    if (run_id != result.run_id or result.revision != row["revision"]
            or bool(result.revision) != bool(row["definition"])):
        raise ConflictError("Historical receipt is inconsistent.")
    data = {**result.model_dump(), "role": row["role"], "created_at": row["created_at"]}
    if row["definition"]:
        draft = Proposal.model_validate_json(row["definition"])
        if draft.scope != scope or draft.revision != data["revision"]:
            raise ConflictError("Historical publication is inconsistent.")
        _check_history(result, row["role"], draft)
        data.update(skill_id=draft.skill_id, version=draft.version, review_id=row["review_id"],
                    role_exams=draft.require_role_exams,
                    exam_id=row["exam_id"], sources=[r.cognition_id for r in draft.examples],
                    corrected_runs=[r.origin.run_id for r in draft.examples if r.origin])
    return data
