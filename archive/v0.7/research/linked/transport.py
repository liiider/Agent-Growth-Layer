"""One stateless response per request. A second send needs proof of no returned content."""

import json
import os
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import uuid4

import httpx

from research.handoff import blind

from .pipeline import matches
from .study import CALLS, RUN, SERVER, WEIGHTS, Row, key, read, require, write


@contextmanager
def local_server(writer: bool) -> Iterator[httpx.Client]:
    """Same CPU executable, 6 threads, no prefix reuse; reserve headroom for long drafts."""
    token = secrets.token_urlsafe(32)
    home = RUN/"server"
    home.mkdir(parents=True, exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [
        str(SERVER), "-m", str(WEIGHTS), "--host", "127.0.0.1", "--port", str(port),
        "--alias", "local", "--no-webui", "--no-cache-prompt", "--cache-ram", "0",
        "--no-context-shift", "--parallel", "1", "--ctx-size", "8192" if writer else "4096",
        "--threads", "6", "--threads-batch", "6", "--no-warmup",
    ]
    with (home/(uuid4().hex+".log")).open("xb") as log, httpx.Client(
        base_url=f"http://127.0.0.1:{port}", timeout=1200, trust_env=False
    ) as client:
        process = subprocess.Popen(
            command, stdout=log, stderr=subprocess.STDOUT, cwd=home,
            env={**os.environ, "LLAMA_API_KEY": token},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        try:
            for _ in range(600):
                require(process.poll() is None, "Local runner failed during startup")
                try:
                    if client.get("/health", timeout=2).is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.25)
            else:
                raise TimeoutError("Local health check timed out")
            require(client.get("/props").status_code == 401, "Authentication required")
            client.headers["Authorization"] = "Bearer " + token
            client.get("/props").raise_for_status()
            yield client
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=30)


def local_result(result: Row, limit: int) -> Row:
    choice, usage = result["choices"][0], result["usage"]
    require(not result.get("truncated"), "Input truncated")
    tokens = int(usage["completion_tokens"])
    require(usage["prompt_tokens"] > 0 and tokens >= 0, "Invalid token counters")
    text = choice["message"].get("content") or ""
    valid = tokens <= limit and choice["finish_reason"] == "stop"
    timings = result.get("timings") or {}
    return dict(answer=text if valid else "", raw=text, finish=choice["finish_reason"],
                usage=dict(input_tokens=usage["prompt_tokens"], output_tokens=tokens,
                           cached_input_tokens=timings.get("cache_n", 0)), timings=timings)


def local_call(client: httpx.Client, job: Row) -> Row:
    response = client.post("/v1/chat/completions", json={
        "model": "local", "messages": [{"role": "user", "content": job["body"]}],
        "temperature": 0, "seed": 42, "max_tokens": job["limit"], "cache_prompt": False,
        "stream": False,
    })
    return local_result(response.raise_for_status().json(), job["limit"])


class EmptyTransport(Exception):
    """Transport ended without producing an answer."""


def codex_call(job: Row) -> Row:
    require(job.get("arm") == "D" and job["limit"] == 512, "Only group D can leave host")
    binary = shutil.which("codex")
    if not binary:
        raise FileNotFoundError("Codex CLI missing")
    empty = RUN/"empty"
    empty.mkdir(exist_ok=True)
    require(not any(empty.iterdir()), "Fresh directory required")
    try:
        child = subprocess.run([binary, *blind.OPTIONS], cwd=empty, input=job["body"].encode(),
                               timeout=300, capture_output=True)
        stream = child.stdout
    except subprocess.TimeoutExpired as exc:
        stream = exc.stdout or b""
    events = [json.loads(line) for line in stream.splitlines() if line.strip()]
    if not any(e.get("item") for e in events) and not any(
        e.get("type") == "turn.completed" for e in events
    ):
        raise EmptyTransport("No CLI item: " + key(stream.decode(errors="replace"))[:12])
    result = blind.capture(stream)
    result["raw"] = result["answer"]
    result["finish"] = "stop"
    if result["usage"]["output_tokens"] > job["limit"]:
        result.update(answer="", finish="length")
    return result


def collect(jobs: list[Row], send: Callable[[Row], Row], label: str) -> None:
    threads = set()
    for i, job in enumerate(jobs, 1):
        name = job["key"]
        require(key(job["body"]) == job["prompt"], "Input digest mismatch")
        path = CALLS/(name+".json")
        if path.exists():
            result = read(path)
            require(matches(job, result), "Existing result changed")
        else:
            retries = RUN/"transport"
            fail = retries/(name+".empty")
            attempt = 2 if fail.exists() else 1
            started = retries/f"{name}.{attempt}.start"
            meta = {k: job[k] for k in ("key", "prompt", "limit")}
            write(started, {**meta, "utc_ns": time.time_ns()})
            start = time.perf_counter_ns()
            try:
                response = send(job)
            except (EmptyTransport, httpx.ConnectError) as exc:
                if attempt == 1:
                    write(fail, {**meta, "ns": time.perf_counter_ns()-start,
                                 "cause": type(exc).__name__})
                raise
            result = {**meta, **response, "attempt": attempt, "ns": time.perf_counter_ns()-start}
            write(path, result)
        if "thread" in result:
            require(result["thread"] not in threads, "Repeated conversation")
            threads.add(result["thread"])
        if i == 1 or i % 5 == 0 or i == len(jobs):
            print(label, i, "/", len(jobs), flush=True)


def local(jobs: list[Row], writer: bool = False) -> None:
    if all((CALLS/(job["key"]+".json")).exists() for job in jobs):
        for job in jobs:
            require(matches(job, read(CALLS/(job["key"]+".json"))), "Call changed")
        return
    with local_server(writer) as client:
        collect(jobs, lambda job: local_call(client, job), "write" if writer else "extract")


def preflight() -> None:
    """Do not perform any generation on the preflight path."""
    with local_server(False) as client:
        props = client.get("/props").raise_for_status().json()
        print("Ready; parallel slots:", props.get("total_slots"))
