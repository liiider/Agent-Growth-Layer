from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from server.api.access import require_audit_access
from server.config import Settings, get_settings
from server.core.exam_runner import ExamRunner
from server.core.llm import LlmConfigurationError, build_chat_client
from server.core.prompt_importer import PromptImporter
from server.models.exam import ExamRequest, ExamResponse
from server.models.imported_skill import PromptImportRequest, PromptImportResponse
from server.models.skill import (
    SkillBuildRequest,
    SkillBuildResponse,
    SkillRead,
    SkillStatusUpdate,
    SkillUpdateRequest,
)
from server.storage.exams import ExamRepository
from server.storage.repositories import ImportedSkillRepository
from server.storage.skills import SkillRepository

router = APIRouter(prefix="/v1/skills", tags=["skills"])


def get_imported_skill_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ImportedSkillRepository:
    return ImportedSkillRepository(settings.database_url)


def get_skill_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> SkillRepository:
    return SkillRepository(settings.database_url)


def get_exam_repository(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExamRepository:
    return ExamRepository(settings.database_url)


def get_prompt_importer(
    settings: Annotated[Settings, Depends(get_settings)],
    repository: Annotated[ImportedSkillRepository, Depends(get_imported_skill_repository)],
) -> PromptImporter:
    return PromptImporter(repository, chat_client=build_chat_client(settings))


def get_exam_runner(
    settings: Annotated[Settings, Depends(get_settings)],
    exam_repository: Annotated[ExamRepository, Depends(get_exam_repository)],
) -> ExamRunner:
    try:
        judge = build_chat_client(settings)
    except LlmConfigurationError:
        judge = None
    return ExamRunner(exam_repository, chat_client=judge)


@router.post("/import_prompt", response_model=PromptImportResponse)
def import_prompt(
    request: PromptImportRequest,
    importer: Annotated[PromptImporter, Depends(get_prompt_importer)],
) -> PromptImportResponse:
    return PromptImportResponse(skill=importer.import_prompt(request))


@router.post("/build", response_model=SkillBuildResponse)
def build_skill(
    request: SkillBuildRequest,
    skill_repository: Annotated[SkillRepository, Depends(get_skill_repository)],
) -> SkillBuildResponse:
    return SkillBuildResponse(skill=skill_repository.build_from_cognitions(request))


@router.get("", response_model=list[SkillRead])
def list_skills(
    repository: Annotated[SkillRepository, Depends(get_skill_repository)],
    agent_id: str | None = None,
    domain: str | None = None,
    intent: str | None = None,
    status: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
) -> list[SkillRead]:
    return repository.list(
        agent_id=agent_id,
        domain=domain,
        intent=intent,
        status=status,
        limit=limit,
    )


@router.get("/{skill_id}", response_model=SkillRead)
def get_skill(
    skill_id: str,
    repository: Annotated[SkillRepository, Depends(get_skill_repository)],
) -> SkillRead:
    return repository.get(skill_id)


@router.get("/{skill_id}/versions/{version}", dependencies=[Depends(require_audit_access)])
def get_version(
    skill_id: str,
    version: str,
    repository: Annotated[SkillRepository, Depends(get_skill_repository)],
) -> dict[str, Any]:
    return repository.version(skill_id, version)


@router.patch("/{skill_id}", response_model=SkillRead)
def update_skill(
    skill_id: str,
    request: SkillUpdateRequest,
    repository: Annotated[SkillRepository, Depends(get_skill_repository)],
) -> SkillRead:
    return repository.update(skill_id, request)


@router.patch("/{skill_id}/status", response_model=SkillRead)
def update_skill_status(
    skill_id: str,
    request: SkillStatusUpdate,
    repository: Annotated[SkillRepository, Depends(get_skill_repository)],
) -> SkillRead:
    return repository.update_status(skill_id, request)


@router.post("/{skill_id}/exam", response_model=ExamResponse)
def run_exam(
    skill_id: str,
    request: ExamRequest,
    exam_runner: Annotated[ExamRunner, Depends(get_exam_runner)],
) -> ExamResponse:
    return exam_runner.run(skill_id, request)


@router.get("/{skill_id}/exams/{exam_id}/evidence", dependencies=[Depends(require_audit_access)])
def get_exam_evidence(
    skill_id: str,
    exam_id: str,
    repository: Annotated[ExamRepository, Depends(get_exam_repository)],
) -> dict[str, Any]:
    return repository.evidence(skill_id, exam_id)
