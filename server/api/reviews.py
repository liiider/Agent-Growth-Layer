from typing import Annotated

from fastapi import APIRouter, Depends

from server.config import Settings, get_settings
from server.models.review import ReviewCreate, ReviewResponse
from server.storage.reviews import ReviewRepository

router = APIRouter(prefix="/v1/reviews", tags=["reviews"])


@router.post("", response_model=ReviewResponse)
def create_review(
    request: ReviewCreate,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReviewResponse:
    return ReviewRepository(settings.database_url).create(request)
