"""Local, transient llama.cpp sessions for blinded one-token decisions."""

import hashlib
import os
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx


def fingerprint(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@contextmanager
def server(
    binary: Path, weights: Path, log: Path, *, embed: bool = False,
) -> Iterator[httpx.Client]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [
        str(binary.resolve(strict=True)), "-m", str(weights.resolve(strict=True)),
        "--host", "127.0.0.1", "--port", str(port), "--alias", "local",
        "--no-webui", "--no-cache-prompt", "--cache-ram", "0", "--parallel", "1",
        "--ctx-size", "4096", "--threads", "6", "--threads-batch", "6", "--no-warmup",
    ]
    if embed:
        command.extend(["--embedding", "--pooling", "mean"])
    with log.open("xb") as output, httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=90,
    ) as client:
        process = subprocess.Popen(
            command, stdout=output, stderr=subprocess.STDOUT, cwd=log.parent,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            for _ in range(200):
                if process.poll() is not None:
                    raise RuntimeError(f"Model server stopped. Inspect {log}")
                try:
                    if client.get("/health", timeout=1).is_success:
                        break
                except httpx.TransportError:
                    pass  # Server has not started listening yet.
                time.sleep(0.15)
            else:
                raise TimeoutError(f"Model startup timeout. Inspect {log}")
            yield client
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)


class ChoiceModel:
    def __init__(self, client: httpx.Client):
        self.client = client

    def __call__(self, messages: list[dict[str, str]], codes: dict[str, str]) -> str:
        response = self.client.post("/v1/chat/completions", json={
            "model": "local", "messages": messages, "temperature": 0, "seed": 42,
            "max_tokens": 1, "cache_prompt": False,
            "grammar": "root ::= [" + "".join(codes) + "]",
        })
        reply = response.raise_for_status().json()["choices"][0]["message"]["content"].strip()
        if reply not in codes:
            raise ValueError("Invalid action")
        return codes[reply]
