"""Final policy checks shared by skill creation, exams, review and guidance selection."""

from collections.abc import Mapping
from typing import Any

from server.core.skill_policy import has_passing_exam
from server.models.skill import SkillRead
from server.storage.events import scope_of

Scope = tuple[str, str, str]


def source_allowed(
    row: Mapping[str, Any], scope: Scope, references: list[str], *, candidate: bool = False
) -> bool:
    if (
        (row["agent_id"], row["domain"], row["intent"]) != scope
        or not row["same_origin"]
        or row["quarantined_origin"]
        or row["superseded_by"] is not None
        or row["experience_id"] not in references
        or row["status"] not in {"candidate", "verified"}
    ):
        return False
    if candidate and (row["governed"] or row["status"] != "candidate"):
        return False
    if "high" in (row["risk_level"], row["origin_risk"]):
        return not candidate and row["status"] == "verified"
    return True


def skill_allowed(skill: SkillRead, scope: Scope, valid_sources: set[str], approved: bool) -> bool:
    return (
        scope_of(skill) == scope
        and skill.status == "verified"
        and has_passing_exam(skill)
        and (not skill.review_required or approved)
        and bool(skill.evidence_refs)
        and all(ref in valid_sources for ref in skill.evidence_refs)
    )


def import_allowed(row: Mapping[str, Any], scope: Scope, references: list[str]) -> bool:
    return (
        (row["agent_id"], row["domain"], row["intent"]) == scope
        and row["status"] == "candidate"
        and bool(row["import_id"])
        and row["import_id"] in references
    )
