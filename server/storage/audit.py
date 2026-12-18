"""Read a consistent trace using projections that omit prompts, outputs and free-text notes."""

import json
import sqlite3
from typing import Any

from server.core.errors import NotFoundError
from server.models.audit import AuditResponse
from server.storage.events import digest
from server.storage.sqlite import connect, decode_json, initialize_database

ScopeKey = tuple[str, str, str]
Sources = dict[str, list[dict[str, Any]]]
OUTCOMES = frozenset(
    {
        "success",
        "succeeded",
        "passed",
        "failed",
        "corrected",
        "rejected",
        "cancelled",
        "timeout",
        "error",
        "unknown",
    }
)


def _scope(row: sqlite3.Row) -> ScopeKey:
    return row["agent_id"], row["domain"], row["intent"]


def _checked(row: sqlite3.Row | None, scope: ScopeKey | None) -> sqlite3.Row:
    if row is None or (scope is not None and _scope(row) != scope):
        raise NotFoundError("Audit record not found.")
    return row


class AuditRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        initialize_database(database_url)

    def migration_reviews(self, scope: ScopeKey) -> list[dict[str, Any]]:
        with connect(self.database_url) as db:
            return [
                dict(row)
                for row in db.execute(
                    """SELECT t.skill_id, t.version, t.previous_status, t.reason, t.created_at,
                          s.status AS current_status FROM skill_transitions t
                   JOIN skills s ON s.id = t.skill_id WHERE t.reason = 'legacy_unbound_exam'
                   AND s.agent_id = ? AND s.domain = ? AND s.intent = ? ORDER BY t.rowid""",
                    scope,
                )
            ]

    def summary(self, scope: ScopeKey) -> dict[str, int]:
        with connect(self.database_url) as db:
            counts = db.execute(
                """SELECT count(*) AS total, count(guidance_id) AS linked,
                   count(injected_rules) AS confirmed FROM experiences
                   WHERE agent_id = ? AND domain = ? AND intent = ?""",
                scope,
            ).fetchone()
        return {
            "linked": counts["linked"],
            "unlinked": counts["total"] - counts["linked"],
            "injection_unknown": counts["linked"] - counts["confirmed"],
            "confirmed": counts["confirmed"],
        }

    def trace(
        self, kind: str, key: str, scope: ScopeKey | None, version: str | None = None
    ) -> AuditResponse:
        with connect(self.database_url) as db:
            db.execute("BEGIN")
            if kind == "skill":
                refs, sources = _skill_sources(db, key, scope, version)
            elif kind == "cognition":
                row = _checked(
                    db.execute(
                        """SELECT c.agent_id, c.domain, c.intent, c.experience_id
                           FROM cognitions c JOIN experiences x ON x.id = c.experience_id
                           WHERE c.id = ? AND x.agent_id = c.agent_id
                           AND x.domain = c.domain AND x.intent = c.intent""",
                        (key,),
                    ).fetchone(),
                    scope,
                )
                refs = [row["experience_id"]]
                sources = {
                    "experiences": [{"id": ref} for ref in refs],
                    "skills": _derived_skills(db, row["experience_id"], key),
                    "reviews": _source_reviews(db, kind, key),
                }
            elif kind in {"experience", "guidance", "run"}:
                sources = _task_sources(db, kind, key, scope)
                refs = [entry["id"] for entry in sources["guidance"] + sources["feedback"]]
            else:
                raise NotFoundError("Unsupported audit object type.")
        return AuditResponse(object_type=kind, object_id=key, evidence_refs=refs, sources=sources)


def _derived_skills(
    db: sqlite3.Connection, experience_id: str, cognition_id: str | None = None
) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.execute(
            """SELECT v.skill_id AS id, v.version,
                      (SELECT e.id FROM exams e WHERE e.skill_id = v.skill_id
                       AND e.skill_version = v.version ORDER BY e.rowid DESC LIMIT 1) AS exam_id
               FROM cognitions c JOIN skill_sources rel ON c.id = rel.cognition_id
               JOIN skills s ON rel.skill_id = s.id
               JOIN skill_versions v ON v.skill_id = s.id
               JOIN experiences x ON x.id = c.experience_id
               WHERE c.experience_id = ? AND (? IS NULL OR c.id = ?)
               AND s.agent_id = c.agent_id AND s.domain = c.domain AND s.intent = c.intent
               AND x.agent_id = c.agent_id AND x.domain = c.domain AND x.intent = c.intent
               GROUP BY v.rowid ORDER BY v.rowid""",
            (experience_id, cognition_id, cognition_id),
        )
    ]


def _source_reviews(db: sqlite3.Connection, kind: str, key: str) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in db.execute(
            """SELECT id, decision, reviewer, new_status, created_at FROM reviews
               WHERE object_type = ? AND object_id = ? ORDER BY rowid""",
            (kind, key),
        )
    ]


def _task_sources(db: sqlite3.Connection, kind: str, key: str, scope: ScopeKey | None) -> Sources:
    sources: Sources = {
        "guidance": [],
        "experiences": [],
        "cognitions": [],
        "feedback": [],
        "skills": [],
        "reviews": [],
    }
    experience = None
    if kind == "experience":
        experience = _checked(
            db.execute("SELECT * FROM experiences WHERE id = ?", (key,)).fetchone(), scope
        )
        key = experience["guidance_id"]
        scope = _scope(experience)
    if kind == "run":
        if scope is None:
            raise NotFoundError("Run requires scope.")
        run = _checked(
            db.execute(
                """SELECT id, agent_id, domain, intent FROM guidance_requests
               WHERE agent_id = ? AND domain = ? AND intent = ? AND run_id = ?""",
                (*scope, key),
            ).fetchone(),
            scope,
        )
        key = run["id"]
    if key:
        guide = _checked(
            db.execute(
                """SELECT id, agent_id, domain, intent, risk_level, created_at, task_id,
                          run_id, event_id, policy_version, diagnostics
                   FROM guidance_requests WHERE id = ?""",
                (key,),
            ).fetchone(),
            scope,
        )
        rules = [
            {**dict(row), "evidence_refs": json.loads(row["evidence_refs"])}
            for row in db.execute(
                """SELECT position, id, version, layer, reason, evidence_refs, exam_id
                   FROM guidance_rules WHERE guidance_id = ? ORDER BY position""",
                (key,),
            )
        ]
        sources["guidance"].append(
            {**dict(guide), "rules": rules, "diagnostics": json.loads(guide["diagnostics"] or "{}")}
        )
        experience = db.execute(
            """SELECT * FROM experiences WHERE guidance_id = ?
               AND agent_id = ? AND domain = ? AND intent = ?""",
            (key, *_scope(guide)),
        ).fetchone()
    if experience is None:
        return sources
    exp_id = experience["id"]
    outcome = experience["result_status"]
    sources["skills"] = _derived_skills(db, exp_id)
    sources["reviews"] = _source_reviews(db, "experience", exp_id)
    sources["experiences"].append(
        {
            "id": exp_id,
            "event_id": experience["event_id"],
            "task_id": experience["task_id"],
            "run_id": experience["run_id"],
            "guidance_id": experience["guidance_id"],
            "injected_rules": json.loads(experience["injected_rules"] or "null"),
            "execution_refs": json.loads(experience["execution_refs"]),
            "result_status": outcome if outcome in OUTCOMES else "unknown",
            "output_digest": digest(experience["agent_output"]),
            "has_feedback": bool(experience["feedback"]),
            "created_at": experience["created_at"],
        }
    )
    sources["feedback"] = [
        dict(row)
        for row in db.execute(
            """SELECT id, event_id, feedback_type, score, created_at FROM feedback
               WHERE experience_id = ? ORDER BY rowid""",
            (exp_id,),
        )
    ]
    sources["cognitions"] = [
        dict(row)
        for row in db.execute(
            """SELECT id, status, superseded_by, created_at FROM cognitions
               WHERE experience_id = ? ORDER BY rowid""",
            (exp_id,),
        )
    ]
    return sources


def _skill_sources(
    db: sqlite3.Connection, key: str, scope: ScopeKey | None, version: str | None
) -> tuple[list[str], Sources]:
    skill = _checked(db.execute("SELECT * FROM skills WHERE id = ?", (key,)).fetchone(), scope)
    versions = db.execute(
        """SELECT version, evidence_refs, created_at FROM skill_versions
           WHERE skill_id = ? AND (? IS NULL OR version = ?) ORDER BY rowid""",
        (key, version, version),
    ).fetchall()
    if not versions:
        raise NotFoundError("Unknown skill version.")
    refs = decode_json(versions[-1]["evidence_refs"]) or []
    cognitions = []
    for ref in refs:
        row = db.execute(
            """SELECT id, status, experience_id, superseded_by FROM cognitions
               WHERE id = ? AND agent_id = ? AND domain = ? AND intent = ?""",
            (ref, *_scope(skill)),
        ).fetchone()
        if row:
            cognitions.append(dict(row))
    return refs, {
        "cognitions": cognitions,
        "experiences": [{"id": row["experience_id"]} for row in cognitions],
        "versions": [
            {**dict(row), "evidence_refs": decode_json(row["evidence_refs"])} for row in versions
        ],
        **_publication_history(db, key, version, _scope(skill)),
    }


def _publication_history(
    db: sqlite3.Connection, key: str, version: str | None, scope: ScopeKey
) -> Sources:
    params = (key, version, version)
    exams = []
    for row in db.execute(
        """SELECT id AS exam_id, skill_version, completed, case_version, reviewer,
                  evaluator, score, passed, status_before, status_after, evidence_refs, created_at
           FROM exams WHERE skill_id = ? AND (? IS NULL OR skill_version = ?) ORDER BY rowid""",
        params,
    ):
        exams.append(
            {
                **dict(row),
                "completed": bool(row["completed"]),
                "passed": bool(row["passed"]),
                "score": row["score"] if row["completed"] or row["skill_version"] is None else None,
                "evidence_refs": json.loads(row["evidence_refs"]),
            }
        )
    reviews = [
        dict(row)
        for row in db.execute(
            """SELECT id, skill_version, exam_id, decision, reviewer, new_status, created_at
           FROM reviews WHERE object_type = 'skill' AND object_id = ?
           AND (? IS NULL OR skill_version = ?) ORDER BY rowid""",
            params,
        )
    ]
    transitions = [
        dict(row)
        for row in db.execute(
            """SELECT version, previous_status, new_status, reason, source_id, created_at
           FROM skill_transitions WHERE skill_id = ? AND (? IS NULL OR version = ?)
           ORDER BY rowid""",
            params,
        )
    ]
    guidance = []
    for row in db.execute(
        """SELECT g.id, g.task_id, g.run_id, r.version, r.position, r.exam_id, g.created_at,
                  e.id AS experience_id, e.injected_rules
           FROM guidance_rules r JOIN guidance_requests g ON g.id = r.guidance_id
           LEFT JOIN experiences e ON e.guidance_id = g.id
           WHERE r.id = ? AND (? IS NULL OR r.version = ?) AND r.layer = 'verified'
           AND g.agent_id = ? AND g.domain = ? AND g.intent = ? ORDER BY g.rowid""",
        (*params, *scope),
    ):
        entry = dict(row)
        refs = json.loads(entry.pop("injected_rules") or "null")
        entry["injected"] = None if refs is None else {"id": key, "version": row["version"]} in refs
        guidance.append(entry)
    return {"exams": exams, "reviews": reviews, "transitions": transitions, "guidance": guidance}
