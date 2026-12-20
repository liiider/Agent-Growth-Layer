"""Shared read-only tools and storage boundary for a host-bound handoff."""

import json
from pathlib import Path
from typing import Any, Protocol

from agent_growth.boundary import guarded
from agent_growth.project import MAX_REQUEST_SIZE, _plain
from pydantic import Field

from server.models.standard import Record
from server.models.tracking import Identifier


class Reader(Protocol):
    def call(self, name: str, args: dict[str, Any]) -> dict[str, Any]: ...


class GetContext(Record):
    subject: Identifier
    expand: bool = Field(default=False, strict=True)


class RecheckContext(Record):
    run_id: Identifier


TOOLS = {
    "get_context": (GetContext, "Read the authorized step. Use expand for a source passage."),
    "recheck_context": (RecheckContext, "Re-read the same step. Stop on any error or block."),
}


def parse_request(name: str, args: dict[str, Any]) -> GetContext | RecheckContext:
    if name not in TOOLS or len(json.dumps(args, allow_nan=False).encode()) > MAX_REQUEST_SIZE:
        raise ValueError("Unknown tool or invalid request.")
    return TOOLS[name][0].model_validate(args)


def database_path(state: Path) -> Path:
    state.mkdir(mode=0o700, exist_ok=True)
    _plain(state, folder=True)
    database = state / "context.db"
    try:
        with database.open("xb"):
            pass
    except FileExistsError:
        _plain(database)
    return database


def invoke(gateway: Reader, name: str, args: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    return guarded(lambda: gateway.call(name, args))
