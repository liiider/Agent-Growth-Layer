"""Bounded read projections for project tools. Do not expose prompts, answers or review notes."""

from typing import Any

from server.storage.audit import ScopeKey
from server.storage.sqlite import connect, decode_json


def recent_runs(url: str, scope: ScopeKey, limit: int) -> list[str]:
    with connect(url) as db:
        return [
            row[0]
            for row in db.execute(
                """SELECT run_id FROM guidance_requests WHERE agent_id=? AND domain=? AND intent=?
                   AND run_id IS NOT NULL ORDER BY rowid DESC LIMIT ?""",
                (*scope, limit),
            )
        ]


def experiences(url: str, scope: ScopeKey, limit: int) -> list[dict[str, Any]]:
    with connect(url) as db:
        rows = db.execute(
            """SELECT id, task_id, run_id, guidance_id, extraction_status, created_at,
                      injected_rules IS NOT NULL AS injection_confirmed
               FROM experiences WHERE agent_id=? AND domain=? AND intent=?
               ORDER BY rowid DESC LIMIT ?""",
            (*scope, limit),
        )
        return [dict(row) for row in rows]


def skills(
    url: str, scope: ScopeKey, query: str, status: str | None, limit: int
) -> list[dict[str, Any]]:
    with connect(url) as db:
        rows = db.execute(
            """SELECT id, name, version, status, exam_score, evidence_refs, updated_at
               FROM skills WHERE agent_id=? AND domain=? AND intent=?
                 AND (? IS NULL OR status=?) AND instr(lower(name),lower(?))>0
               ORDER BY updated_at DESC, rowid DESC LIMIT ?""",
            (*scope, status, status, query, limit),
        )
        return [{**dict(row), "evidence_refs": decode_json(row["evidence_refs"])} for row in rows]
