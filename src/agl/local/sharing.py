"""Publish approved text through the current user's guarded OpenViking write."""

from typing import Any

from pydantic import Field, field_validator

from ..config import Problem, StrictModel, relative
from ..connection import Connection
from ..records import guarded_write


class Publication(StrictModel):
    name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=5 * 1024 * 1024)

    @field_validator("name")
    @classmethod
    def plain_file(cls, name: str) -> str:
        if "/" in name or not name.lower().endswith((".md", ".markdown", ".txt", ".csv")):
            raise ValueError("Expected a plain text filename")
        return relative(name)

    @field_validator("content")
    @classmethod
    def nonempty(cls, value: str) -> str:
        if not value.strip() or "\0" in value or len(value.encode()) > 5 * 1024 * 1024:
            raise ValueError("Expected a text document")
        return value


def publish(conn: Connection, body: Publication) -> dict[str, Any]:
    directory = conn.shared(writing=True)
    uri = directory + "/" + body.name
    operation = guarded_write(uri, body.content, None)
    result = conn.sdk.batch_write(
        directory, [operation], wait=True, options={"defer_processing": True, "use_snapshot": True}
    )
    if result.get("root_uri") != directory or result.get("conflicts"):
        raise Problem("conflict")
    if result.get("created") != [uri]:
        raise Problem("unavailable")
    return {"path": body.name, "uri": uri}
