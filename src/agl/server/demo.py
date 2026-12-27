"""Serve only the portable sample. No workspace, identity or connector is loaded."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from ..config import Problem

PAGE = Path(__file__).parent / "sample" / "index.html"


def create_app() -> FastAPI:
    if not PAGE.is_file():
        raise Problem("studio_missing")
    app = FastAPI(title="AGL Studio Demo", openapi_url=None)

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"healthy": True}

    @app.get("/")
    def sample() -> FileResponse:
        return FileResponse(
            PAGE,
            headers={
                "Content-Security-Policy": "frame-ancestors 'none'",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
            },
        )

    return app
