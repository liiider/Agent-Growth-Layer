import json
import sqlite3
from collections.abc import Callable
from typing import Any

from server.core.errors import ConflictError
from server.models.experience import ExperienceCreate
from server.models.guidance import GuidanceRequest, GuidanceResponse
from server.storage.events import Receipt, scope_of
from server.storage.sqlite import connect


def record_guidance(
    database_url: str,
    request: GuidanceRequest,
    build: Callable[[sqlite3.Connection, GuidanceRequest], tuple[GuidanceResponse, dict[str, Any]]],
) -> GuidanceResponse:
    # Keep selection and the trace on the same side of any concurrent revision/quarantine.
    with connect(database_url, write=True) as db:
        receipt = Receipt(db, request, "guidance", request, run_id=request.run_id)
        if receipt.replay is not None:
            previous = GuidanceResponse.model_validate_json(receipt.replay)
            rebuilt, _ = build(db, request)
            current = {r.id: r for r in rebuilt.rules}
            if any(
                r.id not in current
                or r.version != current[r.id].version
                or r.layer != current[r.id].layer
                or r.exam_id != current[r.id].exam_id
                or r.evidence_refs != current[r.id].evidence_refs
                for r in previous.rules
            ):
                raise ConflictError("Guidance has changed. Start a new run to get current rules.")
            return previous
        if (
            request.run_id
            and db.execute(
                """SELECT 1 FROM guidance_requests
               WHERE agent_id = ? AND domain = ? AND intent = ? AND run_id = ?""",
                (*scope_of(request), request.run_id),
            ).fetchone()
        ):
            raise ConflictError("Run already has guidance. Retry using the original event ID.")
        response, diagnostics = build(db, request)
        db.execute(
            """INSERT INTO guidance_requests
               (id, agent_id, domain, intent, risk_level, task_id, run_id, event_id,
                policy_version, diagnostics)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                response.id,
                *scope_of(request),
                request.risk_level,
                request.task_id,
                request.run_id,
                request.event_id,
                response.policy_version,
                json.dumps(diagnostics),
            ),
        )
        db.executemany(
            """INSERT INTO guidance_rules
               (guidance_id, position, id, version, layer, reason, evidence_refs, exam_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    response.id,
                    rule.position,
                    rule.id,
                    rule.version,
                    rule.layer,
                    rule.reason,
                    json.dumps(rule.evidence_refs),
                    rule.exam_id,
                )
                for rule in response.rules
            ],
        )
        receipt.save(response.model_dump_json())
        return response


def check_links(db: sqlite3.Connection, request: ExperienceCreate) -> str:
    if not request.guidance_id:
        return request.risk_level or "low"
    row = db.execute(
        """SELECT risk_level FROM guidance_requests WHERE id = ? AND agent_id = ? AND domain = ?
           AND intent = ? AND task_id = ? AND run_id = ?""",
        (request.guidance_id, *scope_of(request), request.task_id, request.run_id),
    ).fetchone()
    if not row:
        raise ConflictError("Guidance does not match this scope, task and run.")
    ranks = {"low": 0, "medium": 1, "high": 2}
    if request.risk_level and ranks[request.risk_level] < ranks[row["risk_level"]]:
        raise ConflictError("Experience cannot downgrade the risk of the run.")
    if db.execute(
        "SELECT 1 FROM experiences WHERE guidance_id = ?", (request.guidance_id,)
    ).fetchone():
        raise ConflictError("Run already has a result. Use feedback for corrections.")
    if request.injected_rules:
        returned = {
            (item["id"], item["version"])
            for item in db.execute(
                "SELECT id, version FROM guidance_rules WHERE guidance_id = ?",
                (request.guidance_id,),
            )
        }
        if any((ref.id, ref.version) not in returned for ref in request.injected_rules):
            raise ConflictError("Injected rule version was not returned for this run.")
    return request.risk_level or row["risk_level"]
