"""Request-scoped authentication shared by administrative and member routes."""

from collections.abc import Iterator
from typing import Annotated, Any, cast

from fastapi import Depends, Request

from ..config import Problem
from ..connection import Connection, connect
from .service import Studio


def get_studio(request: Request) -> Studio:
    return cast(Studio, request.app.state.studio)


Service = Annotated[Studio, Depends(get_studio)]


def session_cookie(request: Request, studio: Studio) -> str:
    return "__Host-agl_reader" if request.state.reader_site else studio.sessions.cookie


def get_member(request: Request, studio: Service) -> Iterator[Connection]:
    """Authenticate each request with its own member key."""
    token = request.cookies.get(session_cookie(request, studio), "")
    session = studio.sessions.get(token, request.state.reader_site)
    if request.state.reader_site and session.user == studio.settings.admin_user:
        raise Problem("forbidden")
    with connect(studio.workspace, member_key=session.key) as conn:
        if session.user != conn.member.user:
            raise Problem("forbidden")
        yield conn


CurrentMember = Annotated[Connection, Depends(get_member)]


def require_admin(conn: CurrentMember, studio: Service) -> None:
    if conn.member.user != studio.settings.admin_user:
        raise Problem("forbidden")
    conn.shared()


def success(result: object = None) -> dict[str, Any]:
    """Use the same status/result envelope for all successful studio requests."""
    return {"status": "ok", "result": result}
