"""Member views use the same authorized records and history as agl inbox/show."""

from typing import Any

from fastapi import APIRouter
from pydantic import Field

from ...catalog import listing, open_item
from ...config import Problem, StrictModel
from ...inbox import browse
from ..dependencies import CurrentMember, Service, success

router = APIRouter()


class SharedFolder(StrictModel):
    path: str = Field(default="", max_length=4096)
    offset: int = Field(default=0, ge=0)


class SharedFile(StrictModel):
    path: str = Field(min_length=1, max_length=4096)


# Keep document paths out of proxy request lines. The server owns the root and scope.
@router.post("/shared/list")
def list_shared(body: SharedFolder, conn: CurrentMember, studio: Service) -> dict[str, Any]:
    result = listing(conn, "shared", body.path, body.offset)
    if studio.workspace is not conn.config:
        raise Problem("not_visible")
    return success({"directory": conn.config.directory, **result})


@router.post("/shared/open")
def open_shared(body: SharedFile, conn: CurrentMember, studio: Service) -> dict[str, Any]:
    if studio.local:
        from ...local.sharing import open_document

        result = open_document(conn, body.path)
        if conn.member.user == studio.local.account.owner and studio.local.site:
            result["reader_site"] = studio.local.site
    else:
        result = open_item(conn, "shared", body.path, None)
    if studio.workspace is not conn.config:
        raise Problem("not_visible")
    return success(result)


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
