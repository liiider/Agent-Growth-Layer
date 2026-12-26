"""Dify chat history and Langfuse observations and scores."""

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlencode

from ..config import Problem
from .base import Cursor, Item, Page, Reader, identifier, item_key, rows, timestamp


def messages(reader: Reader, conversation: str) -> list[dict[str, Any]]:
    params = {"user": reader.feed.scope, "conversation_id": conversation, "limit": "100"}
    chunks = []
    seen = set()
    while True:
        reply = reader.json("/v1/messages", **params)
        chunk = rows(reply["data"])
        for msg in chunk:
            uid = identifier(msg["id"])
            if msg["conversation_id"] != conversation or uid in seen:
                raise Problem("source_format")
            seen.add(uid)
        chunks.append(chunk)
        if reply["has_more"] is False:
            break
        if not chunk or reply["has_more"] is not True:
            raise Problem("incomplete")
        # Each page is oldest-first. The next page precedes the current one.
        params["first_id"] = chunk[0]["id"]
    return [message for chunk in reversed(chunks) for message in chunk]


def dify(reader: Reader, cursor: Cursor) -> Page:
    feed = reader.feed
    data = reader.json(
        "/v1/conversations", user=feed.scope, limit="20", sort_by="-created_at", **cursor
    )
    items = []
    for row in rows(data["data"]):
        uid = identifier(row["id"])
        path = "/v1/messages?" + urlencode({"user": feed.scope, "conversation_id": uid})
        content = None
        if reader.wants(item_key("conversation", uid)):
            content = {"conversation": row, "messages": messages(reader, uid)}
        items.append(
            Item(
                "conversation",
                uid,
                feed.url + path,
                timestamp(row.get("updated_at") or row.get("created_at")),
                content,
            )
        )
    if type(data["has_more"]) is not bool or (not items and data["has_more"]):
        raise Problem("incomplete")
    return Page(items, {"last_id": items[-1].object_id} if data["has_more"] else {})


def score_trace(subject: dict[str, Any]) -> str | None:
    if subject["kind"] == "observation":
        return identifier(subject["traceId"])
    if subject["kind"] == "trace":
        return identifier(subject["id"])
    # An experiment or session with the same ID is not this trace.
    return None


def langfuse(reader: Reader, cursor: Cursor) -> Page:
    feed = reader.feed
    kind = cursor.get("kind", "observation")
    until = cursor.get("until") or datetime.now(UTC).isoformat(timespec="milliseconds")
    since = str(feed.since)
    params = {"limit": "100"}
    if kind == "observation":
        path = "/api/public/v2/observations"
        fields = "core,basic,time,io,metadata,model,usage,prompt,metrics,trace_context"
        params.update(fromStartTime=since, toStartTime=until, fields=fields)
    else:
        path = "/api/public/v3/scores"
        params.update(fromTimestamp=since, toTimestamp=until, fields="details,subject,annotation")
    if "cursor" in cursor:
        params["cursor"] = cursor["cursor"]
    reply = reader.json(path, **params)
    items = []
    for row in rows(reply["data"]):
        if row["projectId"] != feed.scope:
            raise Problem("source_format")
        uid = identifier(row["id"])
        trace: str | None
        if kind == "observation":
            trace = identifier(row["traceId"])
            original = f"/project/{feed.scope}/traces/{quote(trace, safe='')}?" + urlencode(
                {"observation": uid}
            )
        else:
            trace = score_trace(row["subject"])
            original = path + "?" + urlencode({"id": uid})
        content = row if reader.wants(item_key(kind, uid, trace)) else None
        items.append(
            Item(kind, uid, feed.url + original, timestamp(row["updatedAt"]), content, trace)
        )
    token = reply["meta"].get("cursor")
    after: Cursor = {}
    if token is not None:
        after = {"kind": kind, "until": until, "cursor": identifier(token)}
    elif kind == "observation":
        after = {"kind": "score", "until": until}
    return Page(items, after)
