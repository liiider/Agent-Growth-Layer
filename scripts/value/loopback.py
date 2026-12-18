"""Authenticate short-lived, single-process local experiments, including embedding runs."""

import os
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx

from benchmark.local_models import server
from benchmark.protocol import check


def authenticate(client: httpx.Client, token: str) -> None:
    check(client.get("/props").status_code == 401, "Authentication not enabled")
    client.headers["Authorization"] = "Bearer " + token
    client.get("/props").raise_for_status()


@contextmanager
def session(
    binary: Path, weights: Path, log: Path, *, embed: bool = False,
) -> Iterator[httpx.Client]:
    # The frozen public runner inherits its environment. Each CLI owns one process.
    token = secrets.token_urlsafe(32)
    previous = os.environ.get("LLAMA_API_KEY")
    os.environ["LLAMA_API_KEY"] = token
    try:
        with server(binary, weights, log, embed=embed) as client:
            authenticate(client, token)
            yield client
    finally:
        if previous is None:
            os.environ.pop("LLAMA_API_KEY", None)
        else:
            os.environ["LLAMA_API_KEY"] = previous
