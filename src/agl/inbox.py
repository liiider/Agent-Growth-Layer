"""Intersect workspace access with a fresh read under the member's source grant."""

import json
from typing import Any

import httpx
from openviking_sdk import OpenVikingError

from .config import Problem
from .connection import Connection, connect
from .feeds import Reader
from .intake import pages
from .ledger import Ledger
from .records import digest


def visible(
    ledger: Ledger, member: str, key: str | None, trace: str | None
) -> tuple[list[dict[str, Any]], bool]:
    feed = ledger.feed
    if member not in feed.readers or ledger.mode() != "active":
        return [], False
    state, _ = ledger.load()
    if state.error:
        raise Problem("not_visible")
    if not state.entries:
        return [], False
    reader = Reader(feed, member=member, detail=key, before=ledger.require_active)
    found = []
    partial = state.limited or bool(state.cursor)
    for page in pages(reader, {}):
        partial = partial or page.limited
        for item in page.items:
            if (key is not None and item.key != key) or (trace and item.trace != trace):
                continue
            entry = state.entries.get(item.key)
            if not entry or not entry.visible:
                continue
            latest = entry.history[-1]
            if item.updated_at != latest.updated_at:
                continue
            result: dict[str, Any] = {
                **item.pointer(),
                "source": ledger.alias,
                "agent": feed.agent,
                "agents": feed.agents.copy(),
                "version": len(entry.history),
                "received_at": latest.received_at,
                "retention": feed.retention,
            }
            if item.title:
                result["title"] = item.title
            if key is not None:
                # A list permission or an older, less redacted version is insufficient.
                if item.fingerprint() != latest.fingerprint:
                    raise Problem("not_visible")
                raw = ledger.read(ledger.payload(latest.fingerprint))
                if raw is None or digest(raw) != latest.fingerprint:
                    raise Problem("not_visible")
                result.update(
                    content=json.loads(raw)["content"],
                    scope=feed.scope,
                    app=feed.app,
                    history=[
                        {
                            "version": version,
                            "updated_at": revision.updated_at,
                            "received_at": revision.received_at,
                        }
                        for version, revision in enumerate(entry.history, 1)
                    ],
                )
                ledger.require_active()
                return [result], partial
            found.append(result)
    ledger.require_active()
    return found, partial


def browse(
    member: Connection,
    *,
    source: str | None = None,
    agent: str | None = None,
    key: str | None = None,
    trace: str | None = None,
) -> dict[str, Any]:
    """List or open records within the requested view under the member's current grants."""
    config = member.config
    feeds = config.intake().sources
    member.shared()
    items = []
    partial = False
    with connect(config, collector=True) as collector:
        for alias, feed in feeds.items():
            if source is not None and alias != source:
                continue
            if agent is not None and agent not in feed.agents:
                continue
            try:
                rows, incomplete = visible(Ledger(collector, alias), member.name, key, trace)
                items.extend(rows)
                partial = partial or incomplete
            except (Problem, OpenVikingError, httpx.HTTPError, ValueError):
                # Do not leak the existence or identity of a restricted object.
                partial = True
    if key is not None:
        if not items:
            raise Problem("not_visible")
        return items[0]
    return {"items": items, "partial": partial}
