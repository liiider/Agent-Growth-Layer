"""Publish approved text through the current user's guarded OpenViking write."""

from typing import Annotated, Any

from pydantic import AfterValidator, Field, field_validator

from ..config import Problem, StrictModel, relative
from ..connection import Connection
from ..records import digest, guarded_write


def document_name(name: str) -> str:
    if "/" in name or not name.lower().endswith((".md", ".markdown", ".txt", ".csv")):
        raise Problem("invalid")
    return relative(name)


class Publication(StrictModel):
    name: Annotated[str, Field(min_length=1, max_length=255), AfterValidator(document_name)]
    content: str = Field(min_length=1, max_length=5 * 1024 * 1024)
    expected_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @field_validator("content")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip() or "\0" in value or len(value.encode()) > 5 * 1024 * 1024:
            raise ValueError("Expected a text document")
        return value


def open_document(conn: Connection, name: str) -> dict[str, Any]:
    uri = conn.shared() + "/" + document_name(name)
    content = conn.sdk.read_raw(uri)
    return {"uri": uri, "content": content, "sha256": digest(content)}


def publish(conn: Connection, body: Publication) -> dict[str, Any]:
    directory = conn.shared(writing=True)
    uri = directory + "/" + body.name
    receipt = {"path": body.name, "uri": uri, "sha256": digest(body.content)}
    previous = None
    if body.expected_sha256 is not None:
        conn.check_audience(uri)
        previous = conn.sdk.read_raw(uri)
        if digest(previous) != body.expected_sha256:
            raise Problem("conflict")
        if previous == body.content:
            return {**receipt, "status": "unchanged"}
    operation = guarded_write(uri, body.content, previous)
    result = conn.sdk.batch_write(
        directory, [operation], wait=True, options={"defer_processing": True, "use_snapshot": True}
    )
    if result.get("root_uri") != directory or result.get("conflicts"):
        raise Problem("conflict")
    status = "created" if previous is None else "updated"
    if result.get(status) != [uri]:
        raise Problem("unavailable")
    return {**receipt, "status": status}
