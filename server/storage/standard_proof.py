"""Rebuild a routing table from its active evidence and pin the exact exam and approval."""

import json
import sqlite3
from typing import Any

from server.core.errors import ConflictError
from server.core.skill_policy import has_passing_exam
from server.core.standards import evaluate_cases
from server.models.skill import SkillRead
from server.models.standard import (
    Approval,
    Contribution,
    Decision,
    Example,
    Proposal,
    Request,
    Scope,
    ValidationCase,
)
from server.storage.events import digest, scope_of
from server.storage.skills import load_skill
from server.storage.sources import eligible_sources


def receipt(db: sqlite3.Connection, scope: Scope, request: Request) -> Decision | None:
    row = db.execute(
        """SELECT role, request_digest, revision, result FROM standard_decisions
           WHERE agent_id=? AND domain=? AND intent=? AND run_id=?""",
        (*scope.key, request.run_id),
    ).fetchone()
    if row is None:
        return None
    result = Decision.model_validate_json(row["result"])
    if (row["request_digest"] != digest(request.model_dump(mode="json"))
            or row["role"] != request.role or result.run_id != request.run_id
            or row["revision"] != result.revision):
        raise ConflictError("Run ID was used for another request or the receipt changed.")
    return result


def verify_origin(db: sqlite3.Connection, scope: Scope, item: Contribution) -> None:
    if not item.origin:
        return
    source = item.origin
    request = Request(
        actor=item.contributor, run_id=source.run_id, role=source.role,
        facts={item.field: item.value}, allowed_actions=source.allowed_actions,
        risk_level=source.risk_level,
    )
    original = receipt(db, scope, request)
    if (not original or original.reason != "matched" or original.revision != source.revision
            or original.action != item.observed or original.action == item.correction
            or item.correction not in source.allowed_actions):
        raise ConflictError("Correction cannot be tied to an eligible past decision.")


def read_example(
    db: sqlite3.Connection, scope: Scope, key: str, source: dict[str, Any],
) -> Example:
    metadata = json.loads(source["origin_metadata"])
    if not isinstance(metadata, dict) or "agl_standard" not in metadata:
        raise ConflictError("Nonstandard source.")
    event = Contribution.model_validate(metadata["agl_standard"])
    if [event.evidence] != json.loads(source["origin_executions"]):
        raise ConflictError("Execution reference changed.")
    verify_origin(db, scope, event)
    return Example(cognition_id=key, **event.model_dump())


def contributions(db: sqlite3.Connection, scope: Scope, ids: list[str]) -> tuple[Example, ...]:
    if not 2 <= len(ids) <= 64 or len(ids) != len(set(ids)):
        raise ValueError("Supply 2–64 distinct contributions.")
    rows = eligible_sources(db, ids, scope.key)
    if set(rows) != set(ids):
        raise ConflictError("Standard sources are no longer available.")
    return tuple(read_example(db, scope, k, rows[k]) for k in ids)


def verify_sources(db: sqlite3.Connection, scope: Scope, draft: Proposal) -> SkillRead:
    skill = load_skill(db, draft.skill_id)
    if (scope != draft.scope or scope_of(skill) != scope.key or skill.version != draft.version
            or skill.name != draft.candidate_name
            or contributions(db, scope, skill.evidence_refs) != draft.examples):
        raise ConflictError("Standard version or scope changed.")
    return skill


def verify_exam(db: sqlite3.Connection, draft: Proposal, skill: SkillRead, exam_id: str) -> None:
    exam = skill.latest_exam
    if not (
        skill.review_required and has_passing_exam(skill) and exam and exam.exam_id == exam_id
        and exam.case_version == draft.revision and exam.evaluator == "checks" and exam.score == 1
    ):
        raise ConflictError("An exact, complete contrast exam is required.")
    stored = db.execute(
        "SELECT cases FROM exams WHERE skill_id=? AND id=?", (skill.id, exam_id)
    ).fetchone()
    try:
        cases = json.loads(stored["cases"])
        checks = [
            ValidationCase(
                value=row["context"]["value"], expected=draft.action(row["context"]["value"]),
                role=row["context"].get("role"), evidence=row["execution_id"],
            )
            for row in cases
        ]
        rebuilt = [c.model_dump() for c in evaluate_cases(draft, checks)]
    except (TypeError, KeyError, ValueError) as exc:
        raise ConflictError("Incomplete standard exam evidence.") from exc
    if cases != rebuilt or exam.evidence_refs != ["sha256:" + digest(c) for c in rebuilt]:
        raise ConflictError("Stored evidence differs from the tested standard.")


def approved(
    db: sqlite3.Connection, scope: Scope, draft: Proposal, review_id: str,
) -> str:
    skill = verify_sources(db, scope, draft)
    approval = db.execute(
        """SELECT reviewer, exam_id, metadata FROM reviews
           WHERE id=? AND object_type='skill' AND object_id=? AND decision='approve'
           AND skill_version=? AND new_status='verified'""",
        (review_id, draft.skill_id, draft.version),
    ).fetchone()
    if (
        skill.status != "verified" or not approval
        or approval["reviewer"] in {item.contributor for item in draft.examples}
        or json.loads(approval["metadata"]) != {"standard": draft.revision}
    ):
        raise ConflictError("Standard needs independent approval of the exact revision.")
    try:
        decision = Approval(reviewer=approval["reviewer"], exam_id=approval["exam_id"])
    except ValueError as exc:
        raise ConflictError("Invalid standard approval.") from exc
    verify_exam(db, draft, skill, decision.exam_id)
    return decision.exam_id
