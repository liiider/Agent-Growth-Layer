"""Local maintenance is deliberately separate from the MCP tool registry."""

from typing import Any

from agent_growth import __version__
from agent_growth.operations import GetEvidence, Record
from agent_growth.project import Project, ProjectError
from pydantic import BaseModel, ConfigDict, Field

from server.config import seed_directory
from server.core.seed_skills import SeedSkillRepository
from server.models.exam import ExamRequest
from server.models.review import ReviewCreate
from server.models.tracking import Identifier
from server.storage import inspection, search_index
from server.storage.audit import AuditRepository
from server.storage.events import scope_of
from server.storage.sqlite import SCHEMA_VERSION, connect, rebuild_index


class Build(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=256, pattern=r"\S")
    cognition_ids: list[Identifier] = Field(min_length=1, max_length=100)
    event_id: Identifier


def status(project: Project, *, doctor: bool = False) -> Record:
    project.check()
    config = project.config
    with connect(project.url) as db:
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        if schema != SCHEMA_VERSION:
            raise ProjectError(
                "Schema mismatch. Back up the project and check the installed version."
            )
        fts = search_index.available(db)
        ready = (
            fts
            and search_index.ready(db)
            and bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='rule_fts'").fetchone())
        )
        if doctor:
            if (
                db.execute("PRAGMA quick_check").fetchall()[0][0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise ProjectError("Database checks failed. Restore from a known good backup.")
            if not SeedSkillRepository(seed_directory()).list():
                raise ProjectError("Missing templates. Reinstall the AGL package.")
            if config.retrieval_strategy == "bm25" and not ready:
                raise ProjectError(
                    "Search unavailable. Check SQLite FTS5 and run agl index rebuild, "
                    "or set retrieval_strategy to recency."
                )
    return {
        "ok": True,
        "version": __version__,
        "project_id": config.project_id,
        "scope": config.scope,
        "schema_version": schema,
        "retrieval_strategy": config.retrieval_strategy,
        "retrieval_limit": config.retrieval_limit,
        "prompt_budget": config.prompt_budget,
        "fts5": fts,
        "index_ready": ready,
        "summary": AuditRepository(project.url).summary(scope_of(config)),
    }


def experiences(project: Project, key: str | None, limit: int) -> Record:
    if key is not None:
        return GetEvidence(kind="experience", id=key).perform(project)
    if not 1 <= limit <= 100:
        raise ValueError("Invalid limit.")
    return {"experiences": inspection.experiences(project.url, scope_of(project.config), limit)}


def rebuild(project: Project) -> Record:
    project.check()
    result = rebuild_index(project.url)
    if not result["ready"]:
        raise ProjectError("Cannot rebuild search. Check SQLite FTS5 and database integrity.")
    return result


def maintain(project: Project, command: str, key: str | None, body: dict[str, Any]) -> Record:
    engine = project.engine()
    if command == "build":
        draft = Build.model_validate(body)
        return engine.build_skill(**project.config.scope, **draft.model_dump())
    if not key or not body.get("event_id") or not body.get("skill_version"):
        raise ValueError("Expected a skill ID, version and event ID.")
    GetEvidence(kind="skill", id=key).perform(project)
    if command == "exam":
        if (
            set(body) - ExamRequest.model_fields.keys()
            or body.get("require_human_review", True) is not True
        ):
            raise ValueError("Project exams require a separate maintainer decision.")
        return engine.run_exam(key, **{**body, "require_human_review": True})
    allowed = ReviewCreate.model_fields.keys() - {"object_id", "object_type"}
    if command not in {"review", "quarantine"} or set(body) - allowed:
        raise ValueError("Invalid review fields.")
    return engine.review(object_type="skill", object_id=key, **body)
