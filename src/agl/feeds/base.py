"""HTTP boundary and the common representation of one source page."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from ..config import Feed, Problem
from ..connection import secret
from ..records import digest

Cursor = dict[str, str]


def canonical(value: object) -> str:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )


def identifier(value: Any) -> str:
    if not isinstance(value, str) or not value or value in (".", "..") or not value.isprintable():
        raise Problem("source_format")
    return value


def rows(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
        raise Problem("source_format")
    return value


def timestamp(raw: Any, *, millis: bool = False) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        moment = datetime.fromisoformat(raw)
        if not moment.tzinfo:
            raise Problem("source_format")
    elif type(raw) in (int, float):
        moment = datetime.fromtimestamp(raw / 1000 if millis else raw, UTC)
    else:
        raise Problem("source_format")
    return moment.astimezone(UTC).isoformat(timespec="microseconds")


def item_key(kind: str, object_id: str, trace: str | None = None) -> str:
    prefix = quote(trace, safe="") + ":" if trace and kind == "observation" else ""
    return kind + ":" + prefix + quote(object_id, safe="")


@dataclass(frozen=True)
class Item:
    kind: str
    object_id: str
    original: str
    updated_at: str | None
    content: dict[str, Any] | None
    trace: str | None = None
    listing_hash: str | None = None
    # Display only the name from the member's live listing. Keep revision bytes stable.
    title: str | None = None

    @property
    def key(self) -> str:
        return item_key(self.kind, self.object_id, self.trace)

    def pointer(self) -> dict[str, str | None]:
        return {
            "key": self.key,
            "kind": self.kind,
            "object_id": self.object_id,
            "original": self.original,
            "updated_at": self.updated_at,
            "trace": self.trace,
        }

    def encoded(self) -> str:
        return canonical({**self.pointer(), "content": self.content})

    def fingerprint(self) -> str:
        return digest(self.encoded())


@dataclass(frozen=True)
class Page:
    items: list[Item]
    after: Cursor = field(default_factory=dict)
    limited: bool = False


class SourceClient:
    """Read-only requests to a host-approved endpoint, with no redirects or ambient proxy."""

    def __init__(self, url: str, headers: dict[str, str], before: Callable[[], None] | None = None):
        self.before = before
        self.client = httpx.Client(
            base_url=url,
            headers=headers,
            trust_env=False,
            follow_redirects=False,
            timeout=30,
        )

    def get(self, path: str, **params: str) -> httpx.Response:
        if self.before:
            self.before()
        try:
            response = self.client.get(path, params=params)
        except httpx.HTTPError:
            raise Problem("source_unavailable") from None
        if response.status_code != 200:
            raise Problem(
                {
                    401: "source_credentials",
                    403: "source_forbidden",
                    404: "source_missing",
                    429: "rate_limited",
                    400: "source_format",
                }.get(response.status_code, "source_unavailable")
            )
        return response

    def json(self, path: str, **params: str) -> dict[str, Any]:
        body = self.get(path, **params).json()
        if not isinstance(body, dict):
            raise Problem("source_format")
        return body


class Reader(SourceClient):
    """One connection pool per source. Never follow a redirect with a key."""

    def __init__(
        self,
        feed: Feed,
        *,
        member: str | None = None,
        detail: str | None = None,
        before: Callable[[], None] | None = None,
    ):
        self.feed = feed
        self.detail = detail
        self.known: dict[str, str] = {}
        self.listed: dict[str, str | None] = {}
        env = feed.credential_env if member is None else feed.readers[member]
        key = secret(env)
        if member is not None and key == os.environ.get(feed.credential_env):
            raise Problem("forbidden")
        headers = {"X-API-Key": key} if feed.kind == "mem0" else {"Authorization": "Bearer " + key}
        if feed.kind == "langfuse":
            headers["langfuse-project-id"] = feed.scope
        super().__init__(feed.url, headers, before)

    def wants(self, key: str) -> bool:
        return self.feed.retention == "sealed" and self.detail in ("*", key)
