"""Fetch scoped run evidence in one read snapshot without exposing task text."""

from dataclasses import dataclass

from server.models.evaluation import EvaluationRequest
from server.storage.events import scope_of
from server.storage.sqlite import connect, decode_json


@dataclass(frozen=True)
class Outcome:
    recorded: bool
    result: str | None
    injection: bool | None
    execution: bool
    feedback: frozenset[str]
    human_edited: bool | None
    repeat_error: bool | None


def _flag(metadata: object, key: str) -> bool | None:
    value = metadata.get(key) if isinstance(metadata, dict) else None
    return value if isinstance(value, bool) else None


def outcomes(url: str, request: EvaluationRequest) -> dict[str, Outcome]:
    result = {}
    with connect(url) as db:
        db.execute("BEGIN")
        for ids in request.groups.values():
            placeholders = ",".join("?" for _ in ids)
            rows = db.execute(
                f"""SELECT g.run_id, e.id, e.result_status, e.injected_rules, e.execution_refs,
                           e.metadata, GROUP_CONCAT(DISTINCT f.feedback_type) AS feedback
                    FROM guidance_requests g
                    LEFT JOIN experiences e ON e.guidance_id = g.id AND e.agent_id = g.agent_id
                       AND e.domain = g.domain AND e.intent = g.intent AND e.run_id = g.run_id
                       AND e.task_id = g.task_id
                    LEFT JOIN feedback f ON f.experience_id = e.id
                    WHERE g.agent_id = ? AND g.domain = ? AND g.intent = ?
                       AND g.run_id IN ({placeholders}) GROUP BY g.id""",
                (*scope_of(request), *ids),
            )
            for row in rows:
                metadata = decode_json(row["metadata"] or "{}")
                confirmed = row["injected_rules"]
                result[row["run_id"]] = Outcome(
                    recorded=row["id"] is not None,
                    result=row["result_status"],
                    injection=None if confirmed is None else bool(decode_json(confirmed)),
                    execution=bool(decode_json(row["execution_refs"] or "[]")),
                    feedback=frozenset((row["feedback"] or "").split(",")),
                    human_edited=_flag(metadata, "human_edited"),
                    repeat_error=_flag(metadata, "repeat_error"),
                )
    return result
