from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from server import __version__
from server.api import (
    audit,
    cognitions,
    experiences,
    feedback,
    guidance,
    reviews,
    seed_skills,
    skills,
)
from server.config import Settings, get_settings
from server.core.errors import ConflictError, NotFoundError
from server.storage.sqlite import initialize_database


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        initialize_database((settings or get_settings()).database_url)
        yield

    application = FastAPI(
        title="Agent Growth Layer",
        version=__version__,
        lifespan=lifespan,
    )
    if settings is not None:
        application.dependency_overrides[get_settings] = lambda: settings

    for module in (
        guidance,
        seed_skills,
        experiences,
        cognitions,
        feedback,
        skills,
        audit,
        reviews,
    ):
        application.include_router(module.router)

    @application.exception_handler(RequestValidationError)
    async def validation(_: Request, error: RequestValidationError) -> JSONResponse:
        # A model-level validator's input may be the entire private request body.
        detail = [{key: issue[key] for key in ("type", "loc", "msg")} for issue in error.errors()]
        return JSONResponse(status_code=422, content={"detail": detail})

    @application.exception_handler(ConflictError)
    async def conflict(_: Request, error: ConflictError) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(error)})

    @application.exception_handler(NotFoundError)
    async def not_found(_: Request, error: NotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(error)})

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
