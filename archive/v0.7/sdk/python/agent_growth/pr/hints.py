"""Optional, read-only location hints. No memory text, search text or paths reach the Agent."""

import asyncio
import os
from pathlib import Path
from typing import Any

from agent_growth.project import MAX_REQUEST_SIZE, ProjectError, _plain, parse_object
from agent_growth.sag import SagHits

from server.models.context import Asset

from .policy import Profile


def local(name: str) -> Path:
    path = Path(os.environ[name])
    if not path.is_absolute():
        raise ValueError("Expected an absolute host path.")
    _plain(path)
    return path


async def _query(name: str) -> dict[str, Any]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    graph = local("AGL_PR_MEMORY_FILE")
    if graph.stat().st_size > 4 * 1024 * 1024:
        return {}
    params = StdioServerParameters(
        command=str(local("AGL_PR_NODE")), args=[str(local("AGL_PR_MEMORY_SERVER"))],
        env={"MEMORY_FILE_PATH": str(graph)},
    )
    async with asyncio.timeout(6):
        with open(os.devnull, "w", encoding="utf-8") as sink:
            async with (
                stdio_client(params, errlog=sink) as streams,
                ClientSession(*streams) as client,
            ):
                await client.initialize()
                result = await client.call_tool("open_nodes", {"names": [name]})
                return {} if result.isError else (result.structuredContent or {})


def open_node(name: str) -> dict[str, Any]:
    if not os.environ.get("AGL_PR_MEMORY_FILE"):
        return {}
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        try:
            return asyncio.run(_query(name))
        except (ImportError, OSError, ExceptionGroup, ValueError, ProjectError, KeyError):
            return {}  # Optional local integration unavailable.
    return {}  # The synchronous gateway must run in a worker, as in the MCP server.


def locate(profile: Profile, subject: str, asset: Asset) -> list[str]:
    guide = profile.guide
    if not guide:
        return []
    sources = []
    name = f"agl.{profile.workspace}.{profile.repository_id}.pr.{subject}"
    graph = open_node(name)
    nodes = graph.get("entities", [])
    ref = f"guide:{guide.path}@{guide.blob}"
    if isinstance(nodes, list) and any(
        isinstance(node, dict) and node.get("name") == name
        and node.get("entityType") == "agl.review"
        and isinstance(node.get("observations"), list) and ref in node["observations"]
        for node in nodes
    ):
        sources.append("memory")
    if os.environ.get("AGL_PR_SAG"):
        try:
            with local("AGL_PR_SAG").open("rb") as stream:
                hits = parse_object(stream.read(MAX_REQUEST_SIZE + 1).decode())
            if asset.key in SagHits.model_validate(hits).requested_details([asset]):
                sources.append("sag")
        except (OSError, ValueError, KeyError, RecursionError, ProjectError):
            return sources  # Optional search is never a requirement.
    return sources
