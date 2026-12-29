"""ASGI entry point for a single trusted workspace."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from os import getenv
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from openviking_sdk import OpenVikingError
from pydantic import ValidationError

from ..config import Problem
from ..connection import sdk_problem
from .config import ServerConfig, SetupError
from .routers import admin, catalog, session
from .service import Studio

if TYPE_CHECKING:
    from ..local.access import LocalAccess

STATIC = Path(__file__).parent / "static"
STATUS = {
    "invalid": 400,
    "credentials": 401,
    "forbidden": 403,
    "not_visible": 404,
    "conflict": 409,
    "rate_limited": 429,
    "source_credentials": 403,
    "source_forbidden": 403,
    "source_unavailable": 503,
    "source_format": 502,
    "unavailable": 503,
}


def failure(code: str) -> JSONResponse:
    """Do not reflect input, validation details or SDK error messages into the browser."""
    if code not in STATUS:
        code = "unavailable"
    return JSONResponse({"status": "error", "error": {"code": code}}, status_code=STATUS[code])


async def handle_error(request: Request, exc: Exception) -> JSONResponse:
    if isinstance(exc, OpenVikingError):
        exc = sdk_problem(exc)
    if isinstance(exc, Problem):
        return failure(str(exc))
    if isinstance(exc, RequestValidationError | ValidationError):
        return failure("invalid")
    return failure("unavailable")


def create_app(path: Path, *, origin: str, local: "LocalAccess | None" = None) -> FastAPI:
    """Bind the session, admin and member APIs to the same origin as the static studio."""
    if not path.exists():
        required = ("AGL_OV_URL", "AGL_ACCOUNT", "AGL_ADMIN_USER")
        missing = [key for key in required if not getenv(key)]
        if missing:
            raise SetupError(*missing)
    settings = ServerConfig.from_env(origin)
    studio = Studio(path, settings, local=local)
    host = urlsplit(settings.origin).netloc.lower()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        studio.start()
        try:
            yield
        finally:
            studio.stop()

    app = FastAPI(title="AGL Studio", lifespan=lifespan, openapi_url=None)
    app.state.studio = studio
    for error in (
        Problem,
        OpenVikingError,
        RequestValidationError,
        ValidationError,
        httpx.HTTPError,
        OSError,
        ValueError,
    ):
        app.add_exception_handler(error, handle_error)

    @app.middleware("http")
    async def boundary(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path != "/health" and request.headers.get("host", "").lower() != host:
            return failure("forbidden")
        if request.method not in ("GET", "HEAD") and (
            request.headers.get("origin") != settings.origin
            or request.headers.get("x-agl-request") != "studio"
        ):
            return failure("forbidden")
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": (
                    "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
                    "object-src 'none'; form-action 'self'"
                ),
            }
        )
        return response

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"healthy": True}

    management = admin.router
    if local:
        from ..local.routes import router as management

    for router in (session.router, management, catalog.router):
        app.include_router(router, prefix="/api/v1")
    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="studio")
    return app
