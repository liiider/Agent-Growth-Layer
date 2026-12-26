"""Pinned, transient loopback encoder. Never downloads or runs user-supplied executables."""

import os
import secrets
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx

from benchmark.local_models import fingerprint
from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.loopback import authenticate
from scripts.value.memory import runtime
from scripts.value.routing import unit


@contextmanager
def encoder(
    root: Path, weights: Path, folder: Path, expected: str,
) -> Iterator[httpx.Client]:
    binary, _ = runtime(root, "qwen")
    check(fingerprint(weights) == expected, "Unexpected encoder")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    args = [
        str(binary.resolve(strict=True)), "-m", str(weights.resolve(strict=True)),
        "--host", "127.0.0.1", "--port", str(port), "--alias", "local",
        "--no-webui", "--parallel", "1", "--ctx-size", "512", "--threads", "6",
        "--threads-batch", "6", "--embedding", "--pooling", "cls",
    ]
    token = secrets.token_urlsafe(32)
    with (folder / "encoder.log").open("xb") as output, httpx.Client(
        base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=45,
    ) as client:
        process = subprocess.Popen(
            args, cwd=folder, stdout=output, stderr=subprocess.STDOUT,
            env={**os.environ, "LLAMA_API_KEY": token},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            for _ in range(200):
                if process.poll() is not None:
                    raise RuntimeError("Inspect encoder.log for setup errors.")
                try:
                    ready = client.get("/health", timeout=1).is_success
                except httpx.TransportError:
                    ready = False
                if ready:
                    break
                time.sleep(0.15)
            else:
                raise TimeoutError("Local encoder did not start")
            authenticate(client, token)
            yield client
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)


def features(client: httpx.Client, texts: list[str]) -> Row:
    result = {}
    for text in dict.fromkeys(texts):
        start = time.perf_counter_ns()
        answer = client.post("/v1/embeddings", json={
            "model": "local", "input": [text], "encoding_format": "float",
        }).raise_for_status().json()
        elapsed = (time.perf_counter_ns() - start) // 1000
        [item] = answer["data"]
        embedding = unit(item["embedding"])
        check(len(embedding) == 512 and item["index"] == 0, "Unexpected vector")
        result[hash_value(text)] = {
            "ppm": [round(v * 1000000) for v in embedding],
            "tokens": answer["usage"]["prompt_tokens"], "us": elapsed,
        }
    return result
