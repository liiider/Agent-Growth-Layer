"""Store one approved text or reference and its revision log under the same ACL."""

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from openviking_sdk import BatchWriteOperation
from openviking_sdk.errors import NotFoundError
from pydantic import Field, field_validator

from .config import Identity, Problem, Slug, StrictModel
from .connection import Connection


class Source(StrictModel):
    source: Slug
    object_id: Slug
    version: int = Field(ge=1)
    original: str = Field(max_length=2048)
    updated_at: str | None = None

    @field_validator("original")
    @classmethod
    def location(cls, url: str) -> str:
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.query
            or parts.fragment
            or "\\" in url
            or any(ord(c) <= 32 for c in url)
        ):
            raise ValueError("Expected a stable HTTPS link")
        return url

    @field_validator("updated_at")
    @classmethod
    def zoned(cls, value: str | None) -> str | None:
        if value is not None and datetime.fromisoformat(value).tzinfo is None:
            raise ValueError("Missing timezone")
        return value


class Revision(StrictModel):
    version: int
    original: str
    updated_at: str | None
    saved_at: str
    member: Identity
    sha256: str | None


class Record(Source):
    workspace: Slug
    content: str | None
    history: list[Revision] = Field(min_length=1)


def filename(workspace: str, source: str, object_id: str) -> str:
    return f"{workspace}--{source}--{object_id}.agl.json"


def parse(raw: str, uri: str, workspace: str) -> Record:
    record = Record.model_validate_json(raw)
    if (
        record.workspace != workspace
        or uri.rsplit("/", 1)[-1] != filename(workspace, record.source, record.object_id)
        or record.version != record.history[-1].version
    ):
        raise Problem("conflict")
    return record


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def guarded_write(uri: str, content: str, previous: str | None) -> BatchWriteOperation:
    """Only create an absent file or replace exactly the bytes we read."""
    operation: BatchWriteOperation = {"uri": uri, "content": content}
    if previous is None:
        operation["if_absent"] = True
    else:
        operation["expected_sha256"] = digest(previous)
    return operation


def write_shared(
    conn: Connection, folder: str, uri: str, content: str, previous: str | None
) -> str:
    """Commit one guarded file and require a receipt for the expected operation."""
    operation = guarded_write(uri, content, previous)
    result = conn.sdk.batch_write(
        folder, [operation], wait=True, options={"defer_processing": True, "use_snapshot": True}
    )
    if result.get("root_uri") != folder or result.get("conflicts"):
        raise Problem("conflict")
    status = "created" if previous is None else "updated"
    if result.get(status) != [uri]:
        raise Problem("unavailable")
    return status


def save(conn: Connection, source: Source, file: Path | None) -> dict[str, object]:
    folder = conn.shared(writing=True)
    workspace = conn.config.workspace
    uri = folder + "/" + filename(workspace, source.source, source.object_id)
    content = file.read_bytes().decode("utf-8") if file is not None else None
    history: list[Revision] = []
    receipt = {"uri": uri, "version": source.version}
    raw: str | None
    try:
        raw = conn.sdk.read_raw(uri)
    except NotFoundError:
        raw = None
    else:
        conn.check_audience(uri)
        old = parse(raw, uri, workspace)
        if source.version <= old.version:
            if content == old.content and source.model_dump() == old.model_dump(
                include=set(Source.model_fields)
            ):
                return {**receipt, "status": "unchanged"}
            raise Problem("conflict")
        history = old.history

    change = Revision(
        version=source.version,
        original=source.original,
        updated_at=source.updated_at,
        saved_at=datetime.now(UTC).isoformat(),
        member=conn.name,
        sha256=digest(content) if content is not None else None,
    )
    record = Record(
        **source.model_dump(), workspace=workspace, content=content, history=[*history, change]
    )
    status = write_shared(conn, folder, uri, record.model_dump_json(), raw)
    return {**receipt, "status": status}
