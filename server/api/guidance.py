from typing import Annotated

from fastapi import APIRouter, Depends

from server.api.access import require_audit_access
from server.config import Settings, get_settings
from server.core.engine import GrowthCore
from server.models.evaluation import EvaluationReport, EvaluationRequest
from server.models.guidance import GuidanceRequest, GuidanceResponse

router = APIRouter(prefix="/v1", tags=["guidance"])


@router.post("/guidance", response_model=GuidanceResponse)
def create_guidance(
    request: GuidanceRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> GuidanceResponse:
    return GrowthCore(settings).guide(request)


@router.post("/evaluate", dependencies=[Depends(require_audit_access)])
def evaluate_runs(
    request: EvaluationRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> EvaluationReport:
    return GrowthCore(settings).evaluate(request)
