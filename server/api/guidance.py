from typing import Annotated

from fastapi import APIRouter, Depends

from server.config import Settings, get_settings
from server.core.guidance_builder import GuidanceBuilder
from server.models.guidance import GuidanceRequest, GuidanceResponse
from server.storage.guidance import record_guidance
from server.storage.sqlite import initialize_database

router = APIRouter(prefix="/v1", tags=["guidance"])


@router.post("/guidance", response_model=GuidanceResponse)
def create_guidance(
    request: GuidanceRequest,
    settings: Annotated[Settings, Depends(get_settings)],
) -> GuidanceResponse:
    initialize_database(settings.database_url)
    return record_guidance(settings.database_url, request, GuidanceBuilder(settings).build)
