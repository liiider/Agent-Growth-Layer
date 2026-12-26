"""Exchange an OpenViking personal key for a host-scoped studio session."""

from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import Field, SecretStr

from ...config import StrictModel
from ...connection import Connection, connect
from ..auth import COOKIE, LIFETIME
from ..dependencies import CurrentMember, Service, success

router = APIRouter()


class Login(StrictModel):
    api_key: SecretStr = Field(min_length=1, max_length=4096)


def identity(conn: Connection, studio: Service) -> dict[str, Any]:
    admin = conn.member.user == studio.settings.admin_user
    return success({**conn.identity(), "admin": admin})


@router.post("/session")
def login(body: Login, request: Request, response: Response, studio: Service) -> dict[str, Any]:
    studio.sessions.check_login(request.client.host if request.client else "local")
    key = body.api_key.get_secret_value()
    with connect(studio.workspace, member_key=key) as conn:
        conn.shared()
        token = studio.sessions.issue(conn.member.user, key, request.cookies.get(COOKIE, ""))
        response.set_cookie(
            COOKIE,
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
    studio.sessions.revoke(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/api")
    return success()
