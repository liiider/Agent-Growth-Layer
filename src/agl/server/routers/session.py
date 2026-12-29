"""Exchange an OpenViking personal key for a host-scoped studio session."""

from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import Field, SecretStr

from ...config import Problem, StrictModel
from ...connection import Connection, connect
from ..auth import LIFETIME
from ..dependencies import CurrentMember, Service, success

router = APIRouter()


class Login(StrictModel):
    api_key: SecretStr = Field(min_length=1, max_length=4096)


def identity(conn: Connection, studio: Service) -> dict[str, Any]:
    admin = conn.member.user == studio.settings.admin_user
    return success({**conn.identity(), "admin": admin, "local": studio.local is not None})


@router.get("/profile")
def profile(studio: Service) -> dict[str, Any]:
    return success({"local": studio.local is not None})


@router.post("/session")
def login(body: Login, request: Request, response: Response, studio: Service) -> dict[str, Any]:
    if studio.local:
        raise Problem("forbidden")
    studio.sessions.check_login(request.client.host if request.client else "local")
    return sign_in(body.api_key.get_secret_value(), request, response, studio)


def sign_in(
    key: str, request: Request, response: Response, studio: Service, expected: str | None = None
) -> dict[str, Any]:
    with connect(studio.workspace, member_key=key) as conn:
        if expected is not None and conn.member.user != expected:
            raise Problem("forbidden")
        conn.shared()
        cookie = studio.sessions.cookie
        token = studio.sessions.issue(conn.member.user, key, request.cookies.get(cookie, ""))
        response.set_cookie(
            cookie,
            token,
            httponly=True,
            secure=studio.settings.origin.startswith("https://"),
            samesite="strict",
            max_age=LIFETIME,
            path="/api",
        )
        return identity(conn, studio)


@router.get("/session")
def current(conn: CurrentMember, studio: Service) -> dict[str, Any]:
    conn.shared()
    return identity(conn, studio)


@router.delete("/session")
def logout(request: Request, response: Response, studio: Service) -> dict[str, Any]:
    cookie = studio.sessions.cookie
    studio.sessions.revoke(request.cookies.get(cookie, ""))
    response.delete_cookie(cookie, path="/api")
    return success()
