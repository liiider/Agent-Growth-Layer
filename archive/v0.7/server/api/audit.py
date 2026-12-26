from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from server.api.access import require_audit_access
from server.config import Settings, get_settings
from server.models.audit import AuditResponse
from server.storage.audit import AuditRepository

router = APIRouter(prefix="/v1/audit", tags=["audit"], dependencies=[Depends(require_audit_access)])


def get_audit_repository(settings: Annotated[Settings, Depends(get_settings)]) -> AuditRepository:
    return AuditRepository(settings.database_url)


@router.get("/migrations")
def migration_reviews(
    agent_id: str,
    domain: str,
    intent: str,
    repository: Annotated[AuditRepository, Depends(get_audit_repository)],
) -> list[dict[str, Any]]:
    return repository.migration_reviews((agent_id, domain, intent))


@router.get("/summary")
def get_summary(
    agent_id: str,
    domain: str,
    intent: str,
    repository: Annotated[AuditRepository, Depends(get_audit_repository)],
) -> dict[str, int]:
    return repository.summary((agent_id, domain, intent))


@router.get("/{object_type}/{object_id}", response_model=AuditResponse)
def get_audit(
    object_type: str,
    object_id: str,
    repository: Annotated[AuditRepository, Depends(get_audit_repository)],
    agent_id: str | None = None,
    domain: str | None = None,
    intent: str | None = None,
    version: str | None = None,
) -> AuditResponse:
    scope = None
    if agent_id and domain and intent:
        scope = (agent_id, domain, intent)
    elif object_type == "run" or any(x is not None for x in (agent_id, domain, intent)):
        raise HTTPException(status_code=422, detail="Supply agent_id, domain and intent together.")
    if version is not None and object_type != "skill":
        raise HTTPException(status_code=422, detail="Only skill audits accept version.")
    return repository.trace(object_type, object_id, scope, version)
