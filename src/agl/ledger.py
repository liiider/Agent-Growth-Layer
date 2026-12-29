"""A private OpenViking catalog. Payloads are durable before their page receipt."""

from datetime import UTC, datetime
from typing import Literal

from openviking_sdk import BatchWriteOperation
from openviking_sdk.errors import NotFoundError
from pydantic import Field

from .config import Problem, StrictModel
from .connection import Connection
from .feeds import Cursor, Item, Page
from .feeds.base import canonical
from .records import digest, guarded_write

Mode = Literal["active", "paused", "disabled"]


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


class Revision(StrictModel):
    updated_at: str | None
    received_at: str
    fingerprint: str


class Entry(StrictModel):
    history: list[Revision] = Field(min_length=1)
    listing_hash: str | None
    visible: bool = True


class Progress(StrictModel):
    origin: dict[str, str | None]
    entries: dict[str, Entry] = Field(default_factory=dict)
    cursor: Cursor = Field(default_factory=dict)
    confirmed: list[str] = Field(default_factory=list)
    last_success: str | None = None
    error: str | None = None
    limited: bool = False

    def accept(self, item: Item, received: str) -> bool:
        old = self.entries.get(item.key)
        if (
            old
            and old.visible
            and item.content is None
            and item.listing_hash
            and old.listing_hash == item.listing_hash
        ):
            return False
        signature = item.fingerprint()
        history = old.history if old else []
        if history:
            last = history[-1]
            if last.fingerprint == signature:
                self.entries[item.key] = Entry(history=history, listing_hash=item.listing_hash)
                return False
            if last.updated_at and (not item.updated_at or item.updated_at < last.updated_at):
                raise Problem("stale")
            if any(rev.fingerprint == signature for rev in history):
                raise Problem("stale")
        current = Revision(updated_at=item.updated_at, received_at=received, fingerprint=signature)
        self.entries[item.key] = Entry(history=[*history, current], listing_hash=item.listing_hash)
        return True

    def finish_page(self, page: Page, received: str) -> None:
        self.cursor = page.after
        self.error = None
        if page.after:
            return
        self.limited = page.limited
        if not page.limited:
            # Absence proves loss of visibility, not whether an owner deleted it.
            present = set(self.confirmed)
            for key, entry in self.entries.items():
                if key not in present and entry.visible:
                    self.entries[key] = entry.model_copy(update={"visible": False})
            self.last_success = received
        self.confirmed = []


class Ledger:
    def __init__(self, conn: Connection, alias: str):
        self.conn = conn
        self.alias = alias
        config = conn.config
        self.feed = config.intake().sources[alias]
        # Retain the original scope even if the administrator later retires the
        # config. Credentials, member grants and current Agent mappings stay live.
        self.origin = {
            "workspace": config.workspace,
            "directory": config.directory,
            "source": alias,
            "kind": self.feed.kind,
            "url": self.feed.url,
            "scope": self.feed.scope,
            "app": self.feed.app,
            "since": self.feed.since,
            "retention": self.feed.retention,
        }
        home = f"viking://user/{conn.member.user}/resources"
        self.folder = home + "/agl-" + digest(canonical(self.origin))
        self.state_uri = self.folder + "/progress.state.json"
        self.control_uri = self.folder + "/mode.txt"

    def prepare(self) -> None:
        # The resource namespace itself is not a valid batch root.
        try:
            info = self.conn.sdk.stat(self.folder)
        except NotFoundError:
            self.conn.sdk.mkdir(self.folder)
        else:
            if not info.get("isDir"):
                raise Problem("conflict")

    def read(self, uri: str) -> str | None:
        try:
            return str(self.conn.sdk.read_raw(uri))
        except NotFoundError:
            return None

    def load(self) -> tuple[Progress, str | None]:
        raw = self.read(self.state_uri)
        if raw is None:
            return Progress(origin=self.origin), None
        state = Progress.model_validate_json(raw)
        if state.origin != self.origin:
            raise Problem("conflict")
        return state, raw

    def mode(self) -> Mode:
        raw = self.read(self.control_uri)
        if raw is None:
            return "active"
        if raw == "paused":
            return "paused"
        if raw == "disabled":
            return "disabled"
        if raw == "active":
            return "active"
        raise Problem("unavailable")

    def require_active(self) -> None:
        if self.mode() != "active":
            raise Problem("stopped")

    def set_mode(self, mode: Mode) -> None:
        self.update(self.control_uri, mode, self.read(self.control_uri))

    def commit(self, operations: list[BatchWriteOperation]) -> None:
        result = self.conn.sdk.batch_write(
            self.folder,
            operations,
            wait=True,
            options={"defer_processing": True},
        )
        if result.get("conflicts"):
            raise Problem("conflict")
        done = {
            uri for status in ("created", "updated", "unchanged") for uri in result.get(status, [])
        }
        if result.get("root_uri") != self.folder or done != {op["uri"] for op in operations}:
            raise Problem("unavailable")

    def update(self, uri: str, value: str, raw: str | None) -> str:
        if value != raw:
            self.commit([guarded_write(uri, value, raw)])
        return value

    def checkpoint(self, progress: Progress, raw: str | None) -> str:
        return self.update(self.state_uri, progress.model_dump_json(), raw)

    def payload(self, fingerprint: str) -> str:
        return self.folder + "/" + fingerprint + ".record.json"

    def write_page(self, progress: Progress, page: Page, raw: str | None) -> tuple[Progress, str]:
        received = now()
        # A failed write must leave the last confirmed page intact. Unchanged
        # entries share immutable revision lists with the previous checkpoint.
        staged = progress.model_copy(
            update={
                "entries": dict(progress.entries),
                "confirmed": list(progress.confirmed),
            }
        )
        seen = set(staged.confirmed)
        writes: list[BatchWriteOperation] = []
        for item in page.items:
            if item.key in seen:
                raise Problem("incomplete")
            seen.add(item.key)
            staged.confirmed.append(item.key)
            if staged.accept(item, received):
                encoded = item.encoded()
                # A retry addresses the same bytes, even if a prior batch committed
                # a subset and the client never received a usable response.
                signature = staged.entries[item.key].history[-1].fingerprint
                writes.append(
                    {"uri": self.payload(signature), "content": encoded, "mode": "upsert"}
                )
        if writes:
            self.commit(writes)
        staged.finish_page(page, received)
        return staged, self.checkpoint(staged, raw)
