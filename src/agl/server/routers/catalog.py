"""Member views use the same authorized records and history as agl inbox/show."""

from typing import Any

from fastapi import APIRouter

from ...config import Problem
from ...inbox import browse
from ..dependencies import CurrentMember, Service, success

router = APIRouter()


@router.get("/inbox")
def inbox(
    conn: CurrentMember, studio: Service, source: str | None = None, agent: str | None = None
) -> dict[str, Any]:
    if not conn.config.sync:
        conn.shared()
        return success({"items": [], "partial": False})
    result = browse(conn, source=source, agent=agent)
    if studio.workspace is not conn.config:
        raise Problem("not_visible")
    return success(result)


@router.get("/record")
def record(
    conn: CurrentMember, studio: Service, source: str, key: str, agent: str | None = None
) -> dict[str, Any]:
    if not conn.config.sync:
        raise Problem("not_visible")
    result = browse(conn, source=source, key=key, agent=agent)
    if studio.workspace is not conn.config:
        raise Problem("not_visible")
    return success(result)
