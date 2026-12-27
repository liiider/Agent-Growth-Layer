"""Mem0 OSS and RAGFlow. A reference never triggers a history or file download."""

import base64
from typing import Any
from urllib.parse import quote, unquote

from ..config import Problem
from ..connection import secret
from ..records import digest
from .base import (
    Cursor,
    Item,
    Page,
    Reader,
    SourceClient,
    canonical,
    identifier,
    item_key,
    rows,
    timestamp,
)


def mem0(reader: Reader, cursor: Cursor) -> Page:
    feed = reader.feed
    data = reader.json("/memories", user_id=feed.scope, top_k="1000")
    memories = rows(data["results"])
    items = []
    for row in memories:
        if row.get("user_id") != feed.scope or not isinstance(row["memory"], str):
            raise Problem("source_format")
        uid = identifier(row["id"])
        key = item_key("memory", uid)
        path = "/memories/" + quote(uid, safe="")
        updated = timestamp(row.get("updated_at") or row.get("created_at"))
        token = digest(canonical(row)) if feed.retention == "sealed" else None
        content = None
        if reader.wants(key) and reader.known.get(key) != token:
            history = rows(reader.get(path + "/history").json())
            if any(change.get("memory_id", uid) != uid for change in history):
                raise Problem("source_format")
            content = {"memory": row, "history": history}
        items.append(Item("memory", uid, feed.url + path, updated, content, listing_hash=token))
    # The OSS route has a hard top_k limit and no continuation token.
    return Page(items, limited=len(memories) >= 1000)


def check_ragflow(code: object) -> None:
    """A denied dataset can still return HTTP 200. Never expose its error message."""
    if type(code) is not int:
        raise Problem("source_format")
    if code in (109, 401):
        raise Problem("source_credentials")
    if code == 403:
        raise Problem("source_forbidden")
    if code == 404:
        raise Problem("source_missing")
    if code:
        raise Problem("source_rejected")


def datasets(url: str, reader_env: str, page: int) -> dict[str, Any]:
    """List names and IDs only, with the operator-designated administrator's own key."""
    reader = SourceClient(url, {"Authorization": "Bearer " + secret(reader_env)})
    size = 20
    try:
        result = reader.json("/api/v1/datasets", page=str(page), page_size=str(size))
        check_ragflow(result.get("code"))
        records = rows(result.get("data"))
        total = result.get("total")
        if total is not None and (type(total) is not int or total < 0):
            raise Problem("source_format")
        items = [
            {"id": identifier(row.get("id")), "name": identifier(row.get("name"))}
            for row in records
        ]
        more = len(items) == size and (total is None or page * size < total)
        return {"items": items, "more": more}
    except ValueError:
        raise Problem("source_format") from None
    finally:
        reader.client.close()


def download(reader: Reader, path: str, row: dict[str, Any]) -> dict[str, Any]:
    response = reader.get(path)
    # RAGFlow may report application errors as JSON with HTTP 200. A JSON
    # attachment, however, is the document itself even if it contains "code".
    disposition = response.headers.get("Content-Disposition", "").lstrip().lower()
    if not disposition.startswith("attachment"):
        try:
            body = response.json()
        except ValueError:
            body = None
        if isinstance(body, dict) and "code" in body:
            check_ragflow(body["code"])
    try:
        return {"document": row, "text": response.content.decode("utf-8")}
    except UnicodeDecodeError:
        return {"document": row, "base64": base64.b64encode(response.content).decode("ascii")}


def ragflow(reader: Reader, cursor: Cursor) -> Page:
    feed = reader.feed
    path = f"/api/v1/datasets/{feed.scope}/documents"
    page = int(cursor.get("page", "1"))
    params = {"page": str(page), "page_size": "20", "orderby": "create_time", "desc": "false"}
    if reader.detail and reader.detail.startswith("document:"):
        params["id"] = identifier(unquote(reader.detail.removeprefix("document:")))
    result = reader.json(path, **params)
    check_ragflow(result["code"])
    data = result["data"]
    docs = rows(data["docs"])
    total = data.get("total", data.get("total_datasets"))
    count = int(cursor.get("count", "0")) + len(docs)
    if (
        type(total) is not int
        or count > total
        or (not docs and total > 0)
        or ("total" in cursor and int(cursor["total"]) != total)
    ):
        raise Problem("incomplete")
    items = []
    for row in docs:
        if row.get("dataset_id", row.get("knowledgebase_id", feed.scope)) != feed.scope:
            raise Problem("source_format")
        uid = identifier(row["id"])
        key = item_key("document", uid)
        original = path + "/" + quote(uid, safe="")
        updated = timestamp(row["update_time"], millis=True)
        token = digest(canonical(row)) if updated and feed.retention == "sealed" else None
        content = None
        if reader.wants(key) and (token is None or reader.known.get(key) != token):
            content = download(reader, original, row)
        items.append(
            Item("document", uid, feed.url + original, updated, content, listing_hash=token)
        )
    after = {}
    if count < total:
        after = {"page": str(page + 1), "total": str(total), "count": str(count)}
    return Page(items, after)
