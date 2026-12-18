from typing import Annotated

from fastapi import APIRouter, Depends

from server.config import Settings, get_settings
from server.core.engine import GrowthCore
from server.models.review import ReviewCreate, ReviewResponse

router = APIRouter(prefix="/v1/reviews", tags=["reviews"])


@router.post("", response_model=ReviewResponse)
def create_review(
    request: ReviewCreate,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewResponse:
    return GrowthCore(settings).review(request)
