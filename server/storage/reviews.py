from uuid import uuid4

from server.core.errors import ConflictError, NotFoundError
from server.core.skill_policy import check_cognition_change, review_skill
from server.models.review import ReviewCreate, ReviewResponse
from server.models.tracking import ScopedRequest
from server.storage.events import Receipt
from server.storage.skills import has_valid_sources, load_skill, transition
from server.storage.sqlite import connect, encode_json, initialize_database


class ReviewRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def create(self, request: ReviewCreate) -> ReviewResponse:
        review_id = f"rev_{uuid4().hex[:12]}"
        key = request.object_id
        with connect(self.database_url, write=True) as db:
            skill = None
            cognition = None
            if request.object_type == "skill":
                skill = load_skill(db, key)
                receipt = Receipt(db, skill, "review", request)
            else:
                if request.skill_version or request.exam_id:
                    raise ConflictError("Only skill reviews may reference a skill version or exam.")
                if request.object_type == "cognition":
                    row = db.execute(
                        """SELECT agent_id, domain, intent, status, superseded_by
                           FROM cognitions WHERE id = ?""",
                        (key,),
                    ).fetchone()
                    cognition = row
                else:
                    row = db.execute(
                        "SELECT agent_id, domain, intent FROM experiences WHERE id = ?", (key,)
                    ).fetchone()
                if row is None:
                    raise NotFoundError("Review target not found.")
                receipt = Receipt(db, ScopedRequest.model_validate(dict(row)), "review", request)
            if receipt.replay:
                return ReviewResponse.model_validate_json(receipt.replay)

            new_status = None
            exam_id = None
            if skill:
                new_status = review_skill(skill, request)
                if new_status == "verified" and not has_valid_sources(db, skill):
                    raise ConflictError("Skill sources changed while awaiting review.")
                exam_id = skill.latest_exam.exam_id if skill.latest_exam else None
                if request.exam_id is not None and request.exam_id != exam_id:
                    raise ConflictError("Review refers to a stale exam.")
                transition(
                    db,
                    skill,
                    new_status,
                    "review",
                    review_id,
                    score=skill.exam_score if new_status == "verified" else None,
                )
            if cognition:
                new_status = {
                    "approve": "verified",
                    "reject": "deprecated",
                    "quarantine": "quarantined",
                    "revise": cognition["status"],
                }[request.decision]
                check_cognition_change(
                    cognition["status"], new_status, superseded=bool(cognition["superseded_by"])
                )
                db.execute(
                    "UPDATE cognitions SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (new_status, key),
                )
            version = skill.version if skill else None
            db.execute(
                """INSERT INTO reviews (id, object_type, object_id, decision, reviewer, notes,
                   metadata, skill_version, exam_id, new_status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review_id,
                    request.object_type,
                    key,
                    request.decision,
                    request.reviewer,
                    request.notes,
                    encode_json(request.metadata),
                    version,
                    exam_id,
                    new_status,
                ),
            )
            response = ReviewResponse(
                review_id=review_id,
                object_type=request.object_type,
                object_id=key,
                decision=request.decision,
                reviewer=request.reviewer,
                notes=request.notes,
                new_status=new_status,
                skill_version=version,
                exam_id=exam_id,
            )
            receipt.save(response.model_dump_json())
            return response
