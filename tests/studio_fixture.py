"""Loopback-only browser fixture. All remote requests go to the CLI's in-memory test lab."""

import json
import os
from pathlib import Path
from tempfile import mkdtemp
from unittest.mock import patch

import httpx
import uvicorn
from conftest import Lab

from agl.server.app import create_app


def main() -> None:
    lab = Lab()
    lab.docs = [("returns-policy", 1798243200000, "收到商品后十四天内可以申请退货。".encode())]
    root = Path("data")
    root.mkdir(exist_ok=True)
    path = Path(mkdtemp(prefix="studio-", dir=root)) / "workspace.json"
    config = json.loads(Path("workspace.example.json").read_bytes())
    path.write_text(json.dumps(config), encoding="utf-8")

    async def respond(transport: object, request: httpx.Request) -> httpx.Response:
        return lab.respond(request)

    def send(transport: object, request: httpx.Request) -> httpx.Response:
        return lab.respond(request)

    env = {
        "AGL_ADMIN_USER": "alice-ov",
        "AGL_COLLECTOR": "collector",
        "AGL_COLLECTOR_KEY": "test-collector",
        "AGL_LINK_HANDBOOK": "ragflow https://ragflow.example.org",
        "AGL_HANDBOOK_SYNC": "test-ragflow-sync",
        "AGL_HANDBOOK_READ_BOB": "test-ragflow-bob",
        "AGL_HANDBOOK_READ_ALICE": "test-ragflow-alice",
        "AGL_HANDBOOK_ADMIN_READER": "AGL_HANDBOOK_READ_ALICE",
        "AGL_LINK_MEMORY": "mem0 https://mem0.example.org",
        "AGL_MEMORY_SYNC": "test-mem0-sync",
        "AGL_MEMORY_READ_ALICE": "test-mem0-read",
    }
    with (
        patch.dict(os.environ, env, clear=True),
        patch.object(httpx.HTTPTransport, "handle_request", send),
        patch.object(httpx.AsyncHTTPTransport, "handle_async_request", respond),
    ):
        app = create_app(path, origin="http://127.0.0.1:18864")
        uvicorn.run(app, host="127.0.0.1", port=18864, access_log=False, proxy_headers=False)


if __name__ == "__main__":
    main()
