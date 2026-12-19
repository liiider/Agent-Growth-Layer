"""An owner withdrawal covers one execution ID across all standards in a single workflow."""

import json
import sqlite3

from server.core.errors import ConflictError
from server.core.standards import checked_cases
from server.models.standard import (
    EvidenceImpact,
    EvidenceUse,
    Proposal,
    Scope,
    Withdrawal,
    WithdrawalRecord,
)
from server.storage.events import Receipt


def initialize(db: sqlite3.Connection) -> None:
    db.execute(
        """CREATE TABLE IF NOT EXISTS standard_withdrawals (
          agent_id TEXT NOT NULL, domain TEXT NOT NULL, intent TEXT NOT NULL,
          evidence TEXT NOT NULL, event_id TEXT NOT NULL, reviewer TEXT NOT NULL,
          reason TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (agent_id, domain, intent, evidence)
        )"""
    )


def require_available(db: sqlite3.Connection, scope: Scope, evidence: list[str]) -> None:
    if not 1 <= len(evidence) <= 100:
        raise ValueError("Check one proposal or one exam at a time.")
    marks = ",".join("?" for _ in evidence)
    query = f"""SELECT 1 FROM standard_withdrawals
                WHERE agent_id=? AND domain=? AND intent=? AND evidence IN ({marks}) LIMIT 1"""
    if db.execute(query, (*scope.key, *evidence)).fetchone():
        raise ConflictError("This workflow no longer accepts one of the execution references.")


def _lookup(db: sqlite3.Connection, scope: Scope, evidence: str) -> WithdrawalRecord | None:
    row = db.execute(
        """SELECT evidence, event_id, reviewer, reason, created_at FROM standard_withdrawals
           WHERE agent_id=? AND domain=? AND intent=? AND evidence=?""", (*scope.key, evidence),
    ).fetchone()
    return WithdrawalRecord.model_validate(dict(row)) if row else None


def withdraw(db: sqlite3.Connection, scope: Scope, event: Withdrawal) -> WithdrawalRecord:
    # A trusted owner can also report a reference while an exam is still in progress.
    receipt = Receipt(db, scope, "standard-evidence-withdrawal", event)
    previous = _lookup(db, scope, event.evidence)
    if previous or receipt.replay:
        if (not previous or not receipt.replay
                or WithdrawalRecord.model_validate_json(receipt.replay) != previous):
            raise ConflictError("The execution reference or withdrawal event is already in use.")
        return previous
    db.execute(
        """INSERT INTO standard_withdrawals
           (agent_id, domain, intent, evidence, event_id, reviewer, reason)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (*scope.key, event.evidence, event.event_id, event.reviewer, event.reason),
    )
    saved = _lookup(db, scope, event.evidence)
    if not saved:
        raise ConflictError("Missing withdrawal record.")
    receipt.save(saved.model_dump_json())
    return saved


def _use(scope: Scope, row: sqlite3.Row, evidence: str, latest: bool) -> EvidenceUse | None:
    try:
        draft = Proposal.model_validate_json(row["definition"])
        if (draft.scope != scope or draft.revision != row["revision"]
                or draft.skill_id != row["skill_id"] or draft.version != row["skill_version"]
                or draft.revision != row["case_version"]):
            raise ConflictError("Inconsistent historical exam or publication.")
        cases = checked_cases(draft, json.loads(row["cases"]), json.loads(row["evidence_refs"]))
    except (ValueError, TypeError) as exc:
        raise ConflictError("Cannot reconstruct historical evidence.") from exc
    exam = next((case for case in cases if case.evidence == evidence), None)
    if exam is None and all(r.evidence != evidence for r in draft.examples):
        return None
    return EvidenceUse(
        revision=draft.revision, skill_id=draft.skill_id, exam_id=row["exam_id"], latest=latest,
        kind="exam" if exam else "teaching", role=exam.role if exam else None,
    )


def impact(db: sqlite3.Connection, scope: Scope, evidence: str) -> EvidenceImpact:
    # Inspect pinned historical exams, including releases created before withdrawals existed.
    # This occasional audit is independent of the indexed check on the decision path.
    rows = db.execute(
        """SELECT p.definition, p.revision, p.exam_id, e.skill_id, e.skill_version,
                  e.case_version, e.cases, e.evidence_refs
           FROM standard_publications p LEFT JOIN exams e ON e.id=p.exam_id
           WHERE p.agent_id=? AND p.domain=? AND p.intent=? ORDER BY p.seq DESC""", scope.key,
    )
    uses = tuple(use for i, row in enumerate(rows)
                 if (use := _use(scope, row, evidence, i == 0)) is not None)
    return EvidenceImpact(
        evidence=evidence, uses=uses, withdrawal=_lookup(db, scope, evidence),
    )
