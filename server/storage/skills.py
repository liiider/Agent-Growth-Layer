import json
import sqlite3
from typing import Any
from uuid import uuid4

from server.core.errors import ConflictError, NotFoundError
from server.core.skill_policy import (
    WITHDRAWN,
    assert_version,
    check_status_change,
    has_passing_exam,
    next_version,
)
from server.models.skill import (
    LatestExam,
    SkillBuildRequest,
    SkillRead,
    SkillStatusUpdate,
    SkillUpdateRequest,
)
from server.storage.events import Receipt, scope_of
from server.storage.sqlite import connect, decode_json, encode_json, initialize_database


def _latest_exam(db: sqlite3.Connection, skill_id: str, version: str) -> LatestExam | None:
    row = db.execute(
        """SELECT id, evaluator, score, passed, status_before, status_after, failures,
                  completed, case_version, reviewer, evidence_refs, created_at
           FROM exams WHERE skill_id = ? AND skill_version = ? ORDER BY rowid DESC LIMIT 1""",
        (skill_id, version),
    ).fetchone()
    if not row:
        return None
    return LatestExam(
        exam_id=row["id"],
        skill_version=version,
        evaluator=row["evaluator"],
        completed=bool(row["completed"]),
        case_version=row["case_version"],
        reviewer=row["reviewer"],
        evidence_refs=json.loads(row["evidence_refs"]),
        score=row["score"] if row["completed"] else None,
        passed=bool(row["passed"]),
        status_before=row["status_before"],
        status_after=row["status_after"],
        failures=decode_json(row["failures"]) or [],
        created_at=row["created_at"],
    )


def _from_row(db: sqlite3.Connection, row: sqlite3.Row) -> SkillRead:
    data = dict(row)
    for field in (
        "procedure",
        "constraints",
        "error_patterns",
        "negative_examples",
        "tool_policy",
        "output_guidance",
        "evidence_refs",
    ):
        data[field] = decode_json(data[field]) or []
    data["latest_exam"] = _latest_exam(db, row["id"], row["version"])
    return SkillRead.model_validate(data)


def load_skill(db: sqlite3.Connection, key: str) -> SkillRead:
    row = db.execute("SELECT * FROM skills WHERE id = ?", (key,)).fetchone()
    if row is None:
        raise NotFoundError("Skill not found.")
    return _from_row(db, row)


def _snapshot(db: sqlite3.Connection, key: str) -> None:
    db.execute(
        """INSERT INTO skill_versions (skill_id, version, name, procedure, constraints,
                                       output_guidance, evidence_refs)
           SELECT id, version, name, procedure, constraints, output_guidance, evidence_refs
           FROM skills WHERE id = ?""",
        (key,),
    )


def transition(
    db: sqlite3.Connection,
    skill: SkillRead,
    status: str,
    reason: str,
    source_id: str | None = None,
    *,
    score: float | None = None,
) -> None:
    db.execute(
        """UPDATE skills SET status = ?, exam_score = ?, updated_at = CURRENT_TIMESTAMP
           WHERE id = ? AND version = ?""",
        (status, score, skill.id, skill.version),
    )
    db.execute(
        """INSERT INTO skill_transitions
           (skill_id, version, previous_status, new_status, reason, source_id)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (skill.id, skill.version, skill.status, status, reason, source_id),
    )


def _is_publishable(db: sqlite3.Connection, skill: SkillRead) -> bool:
    if not skill.evidence_refs or not has_passing_exam(skill) or not skill.latest_exam:
        return False
    if (
        skill.review_required
        and not db.execute(
            """SELECT 1 FROM reviews WHERE object_type = 'skill' AND object_id = ?
           AND skill_version = ? AND exam_id = ? AND decision = 'approve'""",
            (skill.id, skill.version, skill.latest_exam.exam_id),
        ).fetchone()
    ):
        return False
    return has_valid_sources(db, skill)


def _eligible_source(
    db: sqlite3.Connection, key: str, scope: tuple[str, str, str]
) -> sqlite3.Row | None:
    source = db.execute(
        """SELECT c.* FROM cognitions c JOIN experiences x ON x.id = c.experience_id
           WHERE c.id = ? AND c.agent_id = ? AND c.domain = ? AND c.intent = ?
           AND x.agent_id = c.agent_id AND x.domain = c.domain AND x.intent = c.intent
           AND c.status IN ('candidate', 'verified') AND c.superseded_by IS NULL
           AND (c.risk_level != 'high' OR c.status = 'verified')
           AND NOT EXISTS (
               SELECT 1 FROM cognitions prior
               WHERE prior.experience_id = c.experience_id AND prior.status = 'quarantined'
           )""",
        (key, *scope),
    ).fetchone()
    if source is None or source["experience_id"] not in (
        decode_json(source["evidence_refs"]) or []
    ):
        return None
    return source


def has_valid_sources(db: sqlite3.Connection, skill: SkillRead) -> bool:
    scope = scope_of(skill)
    return bool(skill.evidence_refs) and all(
        _eligible_source(db, ref, scope) is not None for ref in skill.evidence_refs
    )


def _sources(db: sqlite3.Connection, request: SkillBuildRequest) -> list[sqlite3.Row]:
    if len(set(request.cognition_ids)) != len(request.cognition_ids):
        raise ConflictError("Duplicate cognition reference.")
    rows = []
    for key in request.cognition_ids:
        row = _eligible_source(db, key, scope_of(request))
        if (
            row is None
            and not db.execute("SELECT 1 FROM cognitions WHERE id = ?", (key,)).fetchone()
        ):
            raise NotFoundError("Cognition not found.")
        if row is None:
            raise ConflictError("Cognition is not eligible for this skill scope.")
        rows.append(row)
    return rows


class SkillRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def build_from_cognitions(self, request: SkillBuildRequest) -> SkillRead:
        with connect(self.database_url, write=True) as db:
            receipt = Receipt(db, request, "build", request)
            if receipt.replay:
                return SkillRead.model_validate_json(receipt.replay)
            rows = _sources(db, request)
            key = f"skill_{uuid4().hex[:12]}"
            weights = {r["weight"] for r in rows}
            weight = next(w for w in ("high", "medium", "low") if w in weights)
            confidence = min(0.99, sum(r["confidence"] for r in rows) / len(rows))
            db.execute(
                """INSERT INTO skills (
                   id, agent_id, domain, intent, name, status, weight, confidence, version,
                   procedure, constraints, error_patterns, negative_examples, tool_policy,
                   output_guidance, evidence_refs)
                   VALUES (?, ?, ?, ?, ?, 'candidate', ?, ?, '0.1.0', ?, ?, ?, '[]', '[]', '[]', ?)
                """,
                (
                    key,
                    *scope_of(request),
                    request.name,
                    weight,
                    confidence,
                    encode_json([r["content"] for r in rows]),
                    encode_json(
                        [r["content"] for r in rows if r["type"] in {"constraint", "error_pattern"}]
                    ),
                    encode_json([r["content"] for r in rows if r["type"] == "error_pattern"]),
                    encode_json(request.cognition_ids),
                ),
            )
            db.executemany(
                "INSERT INTO skill_sources (cognition_id, skill_id) VALUES (?, ?)",
                [(ref, key) for ref in request.cognition_ids],
            )
            _snapshot(db, key)
            skill = load_skill(db, key)
            receipt.save(skill.model_dump_json())
            return skill

    def get(self, skill_id: str) -> SkillRead:
        with connect(self.database_url) as db:
            db.execute("BEGIN")
            return load_skill(db, skill_id)

    def version(self, skill_id: str, version: str) -> dict[str, Any]:
        with connect(self.database_url) as db:
            row = db.execute(
                "SELECT * FROM skill_versions WHERE skill_id = ? AND version = ?",
                (skill_id, version),
            ).fetchone()
        if not row:
            raise NotFoundError("Skill version not found.")
        data = dict(row)
        for field in ("procedure", "constraints", "output_guidance", "evidence_refs"):
            data[field] = decode_json(data[field]) or []
        return data

    def update(self, skill_id: str, request: SkillUpdateRequest) -> SkillRead:
        with connect(self.database_url, write=True) as db:
            skill = load_skill(db, skill_id)
            receipt = Receipt(db, skill, f"edit/{skill_id}", request)
            if receipt.replay:
                return SkillRead.model_validate_json(receipt.replay)
            assert_version(skill, request.skill_version)
            if skill.status in WITHDRAWN or skill.status == "testing":
                raise ConflictError("This skill cannot be revised in its current state.")
            fields = {"name", "procedure", "constraints", "output_guidance"}
            changes = request.model_dump(include=fields, exclude_none=True)
            if any(getattr(skill, k) != v for k, v in changes.items()):
                revised = skill.model_copy(update=changes)
                version = next_version(skill.version)
                db.execute(
                    """UPDATE skills SET name = ?, procedure = ?, constraints = ?,
                       output_guidance = ?, version = ? WHERE id = ?""",
                    (
                        revised.name,
                        encode_json(revised.procedure),
                        encode_json(revised.constraints),
                        encode_json(revised.output_guidance),
                        version,
                        skill_id,
                    ),
                )
                _snapshot(db, skill_id)
                transition(db, load_skill(db, skill_id), "candidate", "revision", skill.version)
                skill = load_skill(db, skill_id)
            receipt.save(skill.model_dump_json())
            return skill

    def update_status(self, skill_id: str, request: SkillStatusUpdate) -> SkillRead:
        with connect(self.database_url, write=True) as db:
            skill = load_skill(db, skill_id)
            receipt = Receipt(db, skill, f"status/{skill_id}", request)
            if receipt.replay:
                return SkillRead.model_validate_json(receipt.replay)
            assert_version(skill, request.skill_version)
            check_status_change(skill, request.status)
            if request.status != skill.status:
                transition(db, skill, request.status, "manual_status", request.event_id)
                skill = load_skill(db, skill_id)
            receipt.save(skill.model_dump_json())
            return skill

    def list(
        self,
        *,
        agent_id: str | None = None,
        domain: str | None = None,
        intent: str | None = None,
        status: str | None = None,
        limit: int = 50,
        for_guidance: bool = False,
    ) -> list[SkillRead]:
        filters = {"agent_id": agent_id, "domain": domain, "intent": intent, "status": status}
        clauses = [f"{field} = ?" for field, value in filters.items() if value is not None]
        values: list[Any] = [v for v in filters.values() if v is not None]
        where = "WHERE " + " AND ".join(clauses) if clauses else ""
        with connect(self.database_url) as db:
            db.execute("BEGIN")
            rows = db.execute(
                f"SELECT * FROM skills {where} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (*values, limit),
            )
            skills = [_from_row(db, row) for row in rows]
            if for_guidance:
                return [skill for skill in skills if _is_publishable(db, skill)]
            return skills
