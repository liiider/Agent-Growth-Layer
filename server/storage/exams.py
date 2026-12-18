import json
from typing import Any

from server.core.errors import ConflictError, NotFoundError
from server.core.skill_policy import assert_version
from server.models.exam import ExamRequest, ExamResponse
from server.models.skill import SkillRead
from server.storage.events import Receipt
from server.storage.skills import has_valid_sources, load_skill, transition
from server.storage.sqlite import connect, encode_json, initialize_database


class ExamRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def begin(self, key: str, request: ExamRequest, attempt: str) -> SkillRead | ExamResponse:
        with connect(self.database_url, write=True) as db:
            skill = load_skill(db, key)
            receipt = Receipt(db, skill, f"exam/{key}", request)
            if receipt.replay:
                if receipt.replay.startswith("pending:"):
                    raise ConflictError("This exam is still in progress.")
                return ExamResponse.model_validate_json(receipt.replay)
            assert_version(skill, request.skill_version)
            if skill.status not in {"candidate", "failed"}:
                raise ConflictError("Only candidate or failed skills may enter testing.")
            if not has_valid_sources(db, skill):
                raise ConflictError("Skill sources are missing or no longer eligible.")
            if request.require_human_review and not skill.review_required:
                db.execute("UPDATE skills SET review_required = 1 WHERE id = ?", (key,))
                skill = skill.model_copy(update={"review_required": True})
            transition(db, skill, "testing", "exam_started", attempt)
            receipt.save(f"pending:{attempt}")
            return skill

    def finish(self, request: ExamRequest, result: ExamResponse) -> ExamResponse:
        with connect(self.database_url, write=True) as db:
            current = load_skill(db, result.skill_id)
            receipt = Receipt(db, current, f"exam/{current.id}", request)
            assert_version(current, result.skill_version)
            # A human quarantine during remote scoring always wins.
            interrupted = current.status != "testing"
            if interrupted or (result.passed and not has_valid_sources(db, current)):
                result = result.model_copy(
                    update={
                        "new_status": current.status if interrupted else "failed",
                        "score": None,
                        "passed": False,
                        "completed": False,
                        "failures": [
                            "Exam interrupted by a status change."
                            if interrupted
                            else "Skill sources changed during evaluation."
                        ],
                    }
                )
            db.execute(
                """INSERT INTO exams (
                   id, skill_id, skill_version, evaluator, score, passed, failures, status_before,
                   status_after, completed, case_version, reviewer, rationale, evidence_refs, cases
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.exam_id,
                    current.id,
                    current.version,
                    request.evaluator,
                    result.score if result.completed else 0,
                    int(result.passed),
                    encode_json(result.failures),
                    result.previous_status,
                    result.new_status,
                    int(result.completed),
                    result.case_version,
                    request.reviewer,
                    request.rationale,
                    json.dumps(result.evidence_refs),
                    json.dumps([case.model_dump() for case in request.cases], ensure_ascii=False),
                ),
            )
            if current.status == "testing":
                transition(
                    db, current, result.new_status, "exam", result.exam_id, score=result.score
                )
            receipt.complete(f"pending:{result.exam_id}", result.model_dump_json())
            return result

    def evidence(self, skill_id: str, exam_id: str) -> dict[str, Any]:
        with connect(self.database_url) as db:
            row = db.execute(
                """SELECT id, skill_id, skill_version, case_version, completed, evaluator,
                          reviewer, rationale, score, passed, evidence_refs, cases
                   FROM exams WHERE skill_id = ? AND id = ?""",
                (skill_id, exam_id),
            ).fetchone()
        if not row:
            raise NotFoundError("Exam evidence not found.")
        return {
            **dict(row),
            "cases": json.loads(row["cases"]),
            "evidence_refs": json.loads(row["evidence_refs"]),
            "score": row["score"] if row["completed"] else None,
            "completed": bool(row["completed"]),
            "passed": bool(row["passed"]),
        }
