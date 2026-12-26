"""List and open only the member's configured roots, using live remote reads."""

from typing import Any

from openviking_sdk import OpenVikingError

from .config import Problem, relative
from .connection import Connection, sdk_problem
from .records import parse

SCOPES = ("shared", "resources", "memories", "sessions")


def outside_workspace(conn: Connection, path: str) -> bool:
    return path.lower().endswith(".agl.json") and not path.startswith(conn.config.workspace + "--")


def root(conn: Connection, scope: str) -> str:
    if scope == "shared":
        return conn.shared()
    if not conn.member.private or scope not in SCOPES:
        raise Problem("forbidden")
    return f"viking://user/{conn.member.user}/{scope}"


def listing(conn: Connection, scope: str, path: str = "", offset: int = 0) -> dict[str, Any]:
    if offset < 0 or (scope == "sessions" and (offset or path)):
        raise Problem("invalid")
    prefix = root(conn, scope)
    folder = prefix + "/" + relative(path) if path else prefix
    items = []
    next_offset = None
    if scope == "sessions":
        for session in conn.sdk.list_sessions():
            sid = session["session_id"]
            if session.get("uri") == f"{prefix}/{sid}" and "/" not in relative(sid):
                items.append({"path": sid, "type": "session"})
    else:
        page = conn.sdk.ls_page(folder, offset=offset, limit=100, include_abstract=False)
        for row in page["result"]:
            if row.get("access") not in ("read", "write", "manage"):
                continue
            uri = row["uri"].rstrip("/")
            if uri.rpartition("/")[0] != folder:
                continue
            name = uri[len(prefix) + 1 :]
            if scope == "shared" and outside_workspace(conn, name):
                continue
            items.append({"path": relative(name), "type": "folder" if row["isDir"] else "file"})
        if page["has_more"]:
            if not page["result"]:
                raise Problem("unavailable")
            next_offset = offset + len(page["result"])
    return {"scope": scope, "items": items, "next_offset": next_offset}


def open_item(conn: Connection, scope: str, path: str, archive: str | None) -> dict[str, Any]:
    uri = root(conn, scope) + "/" + relative(path)
    if scope == "sessions":
        if "/" in path or (archive is not None and "/" in relative(archive)):
            raise Problem("invalid")
        if archive is not None:
            return {"uri": uri, "archive": conn.sdk.get_session_archive(path, archive)}
        return {"uri": uri, "context": conn.sdk.get_session_context(path)}
    if archive:
        raise Problem("invalid")
    if scope == "shared" and outside_workspace(conn, path):
        raise Problem("forbidden")
    text = conn.sdk.read(uri)
    if scope == "shared" and path.lower().endswith(".agl.json"):
        record = parse(text, uri, conn.config.workspace)
        return {"uri": uri, **record.model_dump()}
    return {"uri": uri, "content": text}


def doctor(conn: Connection) -> dict[str, Any]:
    scopes: dict[str, str] = {}
    for scope in (*SCOPES, "write"):
        if scope == "write" and not conn.member.write:
            scopes[scope] = "disabled"
            continue
        if scope not in ("shared", "write") and not conn.member.private:
            scopes[scope] = "disabled"
            continue
        try:
            if scope == "write":
                conn.shared(writing=True)
                scopes[scope] = "allowed"
                continue
            page = listing(conn, scope)
            if page["items"]:
                scopes[scope] = "available"
            else:
                scopes[scope] = "partial" if page["next_offset"] else "empty"
        except (Problem, OpenVikingError) as exc:
            error = sdk_problem(exc) if isinstance(exc, OpenVikingError) else exc
            if str(error) not in ("forbidden", "not_visible"):
                raise error from None
            scopes[scope] = str(error)
    write = scopes.pop("write")
    return {**conn.identity(), "scopes": scopes, "write": write}
