"""Project-bound MCP server. Imported only for the optional stdio entry point."""

import asyncio
import json
from typing import Any

from agent_growth import __version__
from agent_growth.boundary import guarded
from agent_growth.operations import OPERATIONS, Record
from agent_growth.project import MAX_REQUEST_SIZE, Project
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server


def _invoke(project: Project, name: str, arguments: Record) -> Record:
    model = OPERATIONS.get(name)
    if model is None or len(json.dumps(arguments, allow_nan=False).encode()) > MAX_REQUEST_SIZE:
        raise ValueError("Unknown operation or oversized request.")
    return model.model_validate(arguments).perform(project)


async def _session(project: Project) -> None:
    server = Server(
        "agent-growth",
        version=__version__,
        instructions=(
            "Use this project's sanitized outcomes only. Candidate guidance is unverified. "
            "Ask the maintainer to review any proposed publication separately."
        ),
    )

    @server.list_tools()
    async def tools() -> list[types.Tool]:
        return [
            types.Tool(
                name=name, description=model.description, inputSchema=model.model_json_schema()
            )
            for name, model in OPERATIONS.items()
        ]

    # Validate with the exact model that produced the schema, so errors do not echo inputs.
    @server.call_tool(validate_input=False)
    async def call(name: str, arguments: dict[str, Any]) -> types.CallToolResult:
        code, payload = await asyncio.to_thread(guarded, lambda: _invoke(project, name, arguments))
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
            structuredContent=payload,
            isError=code != 0,
        )

    async with stdio_server() as streams:
        await server.run(*streams, server.create_initialization_options())


def serve(project: Project) -> None:
    asyncio.run(_session(project))
