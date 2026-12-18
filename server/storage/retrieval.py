"""Rank scoped IDs first, then load only the necessary batches in the same transaction."""

import sqlite3
from collections import Counter
from typing import Any

import yaml
from pydantic import ValidationError

from server.core.eligibility import Scope, import_allowed, skill_allowed
from server.models.guidance import GuidanceRequest
from server.storage import search_index
from server.storage.events import scope_of
from server.storage.skills import _exam_from_row, read_skill
from server.storage.sources import eligible_sources
from server.storage.sqlite import decode_json

Rule = dict[str, Any]
_RECENT = """
    SELECT 'skill' AS kind,id AS object_id,0 AS tier,created_at,rowid AS seq,NULL AS relevance
    FROM skills WHERE agent_id=? AND domain=? AND intent=? AND status='verified'
    UNION ALL
    SELECT 'cognition',id,1,created_at,rowid,NULL FROM cognitions c
    WHERE agent_id=? AND domain=? AND intent=? AND status='candidate' AND ?=0
      AND c.superseded_by IS NULL AND c.risk_level!='high'
      AND NOT EXISTS (SELECT 1 FROM skill_sources rel WHERE rel.cognition_id=c.id)
    UNION ALL
    SELECT 'import',id,1,created_at,rowid,NULL FROM imported_skills
    WHERE agent_id=? AND domain=? AND intent=? AND status='candidate' AND ?=0
    ORDER BY tier,created_at DESC,seq DESC,object_id
"""
_EXAMS = """
    SELECT e.*, EXISTS (
        SELECT 1 FROM reviews r WHERE r.object_type='skill' AND r.object_id=s.id
        AND r.skill_version=s.version AND r.exam_id=e.id AND r.decision='approve'
    ) AS approved
    FROM skills s JOIN exams e ON e.rowid=(
        SELECT last.rowid FROM exams last WHERE last.skill_id=s.id
        AND last.skill_version=s.version ORDER BY last.rowid DESC LIMIT 1)
    WHERE s.id IN ({marks})
"""


def _verified(db: sqlite3.Connection, keys: list[str], scope: Scope) -> dict[str, Rule]:
    marks = ",".join("?" for _ in keys)
    exams = {row["skill_id"]: row for row in db.execute(_EXAMS.format(marks=marks), keys)}
    skills = []
    query = f"SELECT * FROM skills WHERE status='verified' AND id IN ({marks})"
    for row in db.execute(query, keys):
        exam = exams.get(row["id"])
        if exam is None:
            continue
        try:
            skills.append(read_skill(row, _exam_from_row(exam, row["version"])))
        except (ValidationError, ValueError, TypeError, yaml.YAMLError):
            continue  # Unreadable legacy evidence cannot authorize publication.
    refs = list({ref for skill in skills for ref in skill.evidence_refs})
    sources = set(eligible_sources(db, refs, scope))
    selected = {}
    for skill in skills:
        approved = bool(exams[skill.id]["approved"])
        if not skill_allowed(skill, scope, sources, approved) or not skill.latest_exam:
            continue
        selected[skill.id] = {
            "id": skill.id,
            "version": skill.version,
            "name": skill.name,
            "status": skill.status,
            "exam_score": skill.exam_score,
            "output_guidance": skill.output_guidance,
            "instructions": skill.procedure,
            "constraints": skill.constraints,
            "evidence_refs": skill.evidence_refs,
            "latest_exam": skill.latest_exam.model_dump(exclude={"reviewer"}),
        }
    return selected


def _candidates(db: sqlite3.Connection, keys: list[str], scope: Scope) -> dict[str, Rule]:
    selected = {}
    for key, row in eligible_sources(db, keys, scope, candidate=True).items():
        content = row["content"]
        title = content.strip().rstrip(".")
        selected[key] = {
            "id": key,
            "version": "1",
            "name": title if len(title) <= 64 else title[:61] + "...",
            "status": "candidate",
            "weight": "low" if row["risk_level"] == "medium" else row["weight"],
            "confidence": row["confidence"],
            "instructions": [content],
            "constraints": [content] if row["type"] in {"constraint", "error_pattern"} else [],
            "evidence_refs": row["evidence_refs"],
        }
    return selected


def _imports(db: sqlite3.Connection, keys: list[str], scope: Scope) -> dict[str, Rule]:
    marks = ",".join("?" for _ in keys)
    selected = {}
    for row in db.execute(f"SELECT * FROM imported_skills WHERE id IN ({marks})", keys):
        try:
            refs = decode_json(row["evidence_refs"])
            instructions = decode_json(row["procedure"])
            constraints = decode_json(row["constraints"])
        except (ValueError, TypeError, yaml.YAMLError):
            continue
        if not all(
            isinstance(items, list) and all(isinstance(v, str) for v in items)
            for items in (refs, instructions, constraints)
        ) or not import_allowed(dict(row), scope, refs):
            continue
        selected[row["id"]] = {
            "id": row["id"],
            "version": "1",
            "name": row["name"],
            "status": "candidate",
            "weight": row["weight"],
            "confidence": row["confidence"],
            "instructions": instructions,
            "constraints": constraints,
            "evidence_refs": refs,
        }
    return selected


def _collect(
    db: sqlite3.Connection, cursor: sqlite3.Cursor, request: GuidanceRequest, limit: int
) -> tuple[list[Rule], Counter[str]]:
    scope = scope_of(request)
    filtered: Counter[str] = Counter()
    chosen: list[Rule] = []
    counts: Counter[int] = Counter()
    loaders = {"skill": _verified, "cognition": _candidates, "import": _imports}
    while batch := cursor.fetchmany(max(24, limit * 2)):
        current: dict[str, Rule] = {}
        for kind, loader in loaders.items():
            if kind != "skill" and request.risk_level == "high":
                continue
            keys = [
                r["object_id"] for r in batch if r["kind"] == kind and counts[r["tier"]] < limit
            ]
            if keys:
                current.update(loader(db, keys, scope))
        for row in batch:
            tier = row["tier"]
            if counts[tier] >= limit:
                continue
            rule = current.get(row["object_id"])
            if rule is None:
                filtered["ineligible"] += 1
                continue
            counts[tier] += 1
            chosen.append({**rule, "_rank": row["relevance"]})
        if counts[1] >= limit or (request.risk_level == "high" and counts[0] >= limit):
            break
    return chosen, filtered


def select(
    db: sqlite3.Connection, request: GuidanceRequest, query: str | None, limit: int
) -> tuple[list[Rule], Counter[str], str | None]:
    reason = None
    if query is not None:
        if (
            not isinstance(request.context.get("message"), str)
            or not request.context["message"].strip()
        ):
            reason = "empty_context"
        elif not query:
            return [], Counter(), None
        else:
            try:
                if not search_index.available(db):
                    reason = "fts_unavailable"
                elif not search_index.ready(db):
                    reason = "index_not_ready"
                else:
                    cursor = search_index.search(db, request, query)
                    rules, filtered = _collect(db, cursor, request, limit)
                    return rules, filtered, None
            except sqlite3.Error:
                reason = "query_failed"
    scope = scope_of(request)
    high = int(request.risk_level == "high")
    cursor = db.execute(_RECENT, (*scope, *scope, high, *scope, high))
    rules, filtered = _collect(db, cursor, request, limit)
    return rules, filtered, reason
