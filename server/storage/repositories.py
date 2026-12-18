import json
from typing import Any
from uuid import uuid4

from server.core.errors import ConflictError
from server.core.skill_policy import check_cognition_change
from server.models.cognition import CognitionCandidate, CognitionRead, CognitionStatusUpdate
from server.models.experience import ExperienceCreate, ExperienceRead
from server.models.feedback import FeedbackCreate
from server.models.imported_skill import ImportedSkill, PromptImportRequest
from server.models.tracking import EventRequest
from server.storage.events import Receipt
from server.storage.guidance import check_links
from server.storage.sqlite import connect, decode_json, encode_json, initialize_database


class ExperienceRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def create(self, request: ExperienceCreate) -> tuple[str, bool]:
        experience_id = f"exp_{uuid4().hex[:12]}"
        with connect(self.database_url, write=True) as connection:
            receipt = Receipt(connection, request, "experience", request, run_id=request.run_id)
            if receipt.replay is not None:
                return receipt.replay, False
            risk_level = check_links(connection, request)
            connection.execute(
                """
                INSERT INTO experiences (
                  id, agent_id, domain, intent, user_input, agent_output,
                  tools_used, retrieved_context, feedback, result_status,
                  risk_level, extraction_status, metadata, task_id, run_id, guidance_id,
                  event_id, injected_rules, execution_refs
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experience_id,
                    request.agent_id,
                    request.domain,
                    request.intent,
                    request.user_input,
                    request.agent_output,
                    encode_json(request.tools_used),
                    encode_json(request.retrieved_context),
                    request.feedback,
                    request.result_status,
                    risk_level,
                    "queued",
                    encode_json(request.metadata),
                    request.task_id,
                    request.run_id,
                    request.guidance_id,
                    request.event_id,
                    None
                    if request.injected_rules is None
                    else json.dumps([rule.model_dump() for rule in request.injected_rules]),
                    json.dumps(request.execution_refs),
                ),
            )
            receipt.save(experience_id)
        return experience_id, True

    def retry(self, experience: ExperienceRead, event: EventRequest) -> bool:
        with connect(self.database_url, write=True) as db:
            receipt = Receipt(db, experience, f"extract/{experience.id}", event)
            if receipt.replay is not None:
                return False
            updated = db.execute(
                """UPDATE experiences SET extraction_status = 'retrying',
                   updated_at = CURRENT_TIMESTAMP WHERE id = ?
                   AND extraction_status IN ('succeeded', 'failed')""",
                (experience.id,),
            )
            if not updated.rowcount:
                raise ConflictError("Extraction is already in progress.")
            receipt.save(experience.id)
            return True

    def get(self, experience_id: str) -> ExperienceRead | None:
        with connect(self.database_url) as connection:
            row = connection.execute(
                "SELECT * FROM experiences WHERE id = ?",
                (experience_id,),
            ).fetchone()
            if row is None:
                return None

            cognition_rows = connection.execute(
                """SELECT id FROM cognitions WHERE experience_id = ?
                   AND superseded_by IS NULL ORDER BY rowid""",
                (experience_id,),
            ).fetchall()

        return _experience_from_row(
            row,
            cognition_ids=[cognition_row["id"] for cognition_row in cognition_rows],
        )

    def set_extraction_status(self, experience_id: str, status: str) -> None:
        with connect(self.database_url) as connection:
            connection.execute(
                """
                UPDATE experiences
                SET extraction_status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (status, experience_id),
            )


class CognitionRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def create_from_experience(
        self,
        *,
        experience: ExperienceRead,
        candidate: CognitionCandidate,
    ) -> str:
        cognition_id = f"cog_{uuid4().hex[:12]}"
        evidence_refs = [experience.id]
        with connect(self.database_url, write=True) as connection:
            connection.execute(
                """UPDATE cognitions SET superseded_by = ?, updated_at = CURRENT_TIMESTAMP,
                   status = CASE WHEN status = 'quarantined' THEN status ELSE 'deprecated' END
                   WHERE experience_id = ? AND superseded_by IS NULL""",
                (cognition_id, experience.id),
            )
            connection.execute(
                """
                INSERT INTO cognitions (
                  id, experience_id, type, content, agent_id, domain, intent,
                  confidence, risk_level, weight, status, evidence_refs
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cognition_id,
                    experience.id,
                    candidate.type,
                    candidate.content,
                    experience.agent_id,
                    experience.domain,
                    experience.intent,
                    candidate.confidence,
                    experience.risk_level,
                    candidate.weight,
                    "needs_review" if experience.risk_level == "high" else "candidate",
                    encode_json(evidence_refs),
                ),
            )
        return cognition_id

    def list(
        self,
        *,
        agent_id: str | None = None,
        domain: str | None = None,
        intent: str | None = None,
        status: str | None = None,
        limit: int = 50,
        for_guidance: bool = False,
    ) -> list[CognitionRead]:
        clauses: list[str] = []
        values: list[Any] = []
        for field, value in {
            "agent_id": agent_id,
            "domain": domain,
            "intent": intent,
            "status": status,
        }.items():
            if value is not None:
                clauses.append(f"{field} = ?")
                values.append(value)

        if for_guidance:
            # The source of a governed skill must not leak back as an independent candidate.
            clauses.extend(
                [
                    "risk_level != 'high'",
                    "superseded_by IS NULL",
                    """EXISTS (
                        SELECT 1 FROM experiences x WHERE x.id = cognitions.experience_id
                        AND x.agent_id = cognitions.agent_id AND x.domain = cognitions.domain
                        AND x.intent = cognitions.intent
                    )""",
                    """NOT EXISTS (
                        SELECT 1 FROM cognitions prior
                        LEFT JOIN skill_sources s ON s.cognition_id = prior.id
                        WHERE prior.experience_id = cognitions.experience_id
                        AND (s.skill_id IS NOT NULL OR prior.status = 'quarantined')
                    )""",
                ]
            )
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        values.append(limit)
        with connect(self.database_url) as connection:
            rows = connection.execute(
                f"SELECT * FROM cognitions {where} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                values,
            ).fetchall()
        return [
            _cognition_from_row(row)
            for row in rows
            if not for_guidance or row["experience_id"] in (decode_json(row["evidence_refs"]) or [])
        ]

    def get(self, cognition_id: str) -> CognitionRead | None:
        with connect(self.database_url) as connection:
            row = connection.execute(
                "SELECT * FROM cognitions WHERE id = ?",
                (cognition_id,),
            ).fetchone()
        return _cognition_from_row(row) if row else None

    def update_status(
        self, cognition_id: str, request: CognitionStatusUpdate
    ) -> CognitionRead | None:
        with connect(self.database_url, write=True) as connection:
            row = connection.execute(
                "SELECT * FROM cognitions WHERE id = ?", (cognition_id,)
            ).fetchone()
            if not row:
                return None
            cognition = _cognition_from_row(row)
            receipt = Receipt(connection, cognition, f"cognition/{cognition_id}", request)
            if receipt.replay:
                return CognitionRead.model_validate_json(receipt.replay)
            check_cognition_change(
                cognition.status, request.status, superseded=bool(row["superseded_by"])
            )
            if request.status in {"needs_review", "verified"} or (
                cognition.status == "needs_review" and request.status == "candidate"
            ):
                raise ConflictError("Use a human review to validate this cognition.")
            connection.execute(
                """
                UPDATE cognitions
                SET status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (request.status, cognition_id),
            )
            updated = _cognition_from_row(
                connection.execute(
                    "SELECT * FROM cognitions WHERE id = ?", (cognition_id,)
                ).fetchone()
            )
            receipt.save(updated.model_dump_json())
            return updated


class FeedbackRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def get(self, key: str, scope: tuple[str, str, str]) -> dict[str, Any] | None:
        with connect(self.database_url) as db:
            row = db.execute(
                """SELECT f.id, f.experience_id, f.feedback_type, f.content, f.score,
                          f.event_id, f.created_at FROM feedback f
                   JOIN experiences e ON e.id = f.experience_id
                   WHERE f.id = ? AND e.agent_id = ? AND e.domain = ? AND e.intent = ?""",
                (key, *scope),
            ).fetchone()
        return dict(row) if row else None

    def create(self, request: FeedbackCreate, experience: ExperienceRead) -> str:
        feedback_id = f"fb_{uuid4().hex[:12]}"
        with connect(self.database_url, write=True) as connection:
            receipt = Receipt(connection, experience, "feedback", request)
            if receipt.replay is not None:
                return receipt.replay
            connection.execute(
                """
                INSERT INTO feedback (id, experience_id, feedback_type, content, score, event_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    feedback_id,
                    request.experience_id,
                    request.feedback_type,
                    request.content,
                    request.score,
                    request.event_id,
                ),
            )
            receipt.save(feedback_id)
        return feedback_id


class ImportedSkillRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def replay(self, request: PromptImportRequest) -> ImportedSkill | None:
        if not request.event_id:
            return None
        with connect(self.database_url) as connection:
            receipt = Receipt(connection, request, "import", request)
            return ImportedSkill.model_validate_json(receipt.replay) if receipt.replay else None

    def create(
        self,
        request: PromptImportRequest,
        skill: ImportedSkill,
        *,
        import_id: str,
    ) -> ImportedSkill:
        with connect(self.database_url, write=True) as connection:
            receipt = Receipt(connection, request, "import", request)
            if receipt.replay:
                return ImportedSkill.model_validate_json(receipt.replay)
            connection.execute(
                """
                INSERT INTO imported_skills (
                  id, import_id, agent_id, name, domain, intent, status,
                  weight, confidence, procedure, constraints, evidence_refs
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    skill.id,
                    import_id,
                    skill.agent_id,
                    skill.name,
                    skill.domain,
                    skill.intent,
                    skill.status,
                    skill.weight,
                    skill.confidence,
                    encode_json(skill.procedure),
                    encode_json(skill.constraints),
                    encode_json(skill.evidence_refs),
                ),
            )
            receipt.save(skill.model_dump_json())
            return skill

    def list_candidates(
        self,
        *,
        agent_id: str,
        domain: str,
        intent: str,
        limit: int = 20,
    ) -> list[ImportedSkill]:
        with connect(self.database_url) as connection:
            rows = connection.execute(
                """
                SELECT * FROM imported_skills
                WHERE agent_id = ? AND domain = ? AND intent = ? AND status = 'candidate'
                ORDER BY created_at DESC, rowid DESC
                LIMIT ?
                """,
                (agent_id, domain, intent, limit),
            ).fetchall()
        return [_imported_skill_from_row(row) for row in rows]


def _experience_from_row(row: Any, *, cognition_ids: list[str]) -> ExperienceRead:
    return ExperienceRead(
        id=row["id"],
        task_id=row["task_id"],
        run_id=row["run_id"],
        guidance_id=row["guidance_id"],
        event_id=row["event_id"],
        injected_rules=json.loads(row["injected_rules"]) if row["injected_rules"] else None,
        execution_refs=json.loads(row["execution_refs"]),
        agent_id=row["agent_id"],
        domain=row["domain"],
        intent=row["intent"],
        user_input=row["user_input"],
        agent_output=row["agent_output"],
        tools_used=decode_json(row["tools_used"]) or [],
        retrieved_context=decode_json(row["retrieved_context"]) or [],
        feedback=row["feedback"],
        result_status=row["result_status"],
        risk_level=row["risk_level"],
        extraction_status=row["extraction_status"],
        cognition_ids=cognition_ids,
        metadata=decode_json(row["metadata"]) or {},
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _cognition_from_row(row: Any) -> CognitionRead:
    return CognitionRead(
        id=row["id"],
        type=row["type"],
        content=row["content"],
        agent_id=row["agent_id"],
        domain=row["domain"],
        intent=row["intent"],
        confidence=row["confidence"],
        risk_level=row["risk_level"],
        weight=row["weight"],
        status=row["status"],
        evidence_refs=decode_json(row["evidence_refs"]) or [],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _imported_skill_from_row(row: Any) -> ImportedSkill:
    return ImportedSkill(
        id=row["id"],
        name=row["name"],
        status=row["status"],
        agent_id=row["agent_id"],
        domain=row["domain"],
        intent=row["intent"],
        procedure=decode_json(row["procedure"]) or [],
        constraints=decode_json(row["constraints"]) or [],
        evidence_refs=decode_json(row["evidence_refs"]) or [],
        weight=row["weight"],
        confidence=row["confidence"],
    )
