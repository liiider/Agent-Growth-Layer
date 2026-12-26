import os
from contextlib import contextmanager

import httpx
import pytest

from scripts.value import loopback


def test_one_ephemeral_key_per_process_and_restore_environment_on_exit(monkeypatch, tmp_path):
    original = "test-only-existing-value"
    monkeypatch.setenv("LLAMA_API_KEY", original)
    sessions = []

    @contextmanager
    def local(*args, **kwargs):
        expected = os.environ["LLAMA_API_KEY"]
        assert expected and expected != original and expected not in sessions
        sessions.append(expected)

        def serve(request):
            assert request.url.path == "/props"
            valid = request.headers.get("authorization") == "Bearer " + expected
            return httpx.Response(200 if valid else 401)
        with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(serve)) as f:
            yield f

    monkeypatch.setattr(loopback, "server", local)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            with loopback.session(tmp_path, tmp_path, tmp_path) as client:
                assert client.get("/props").is_success
                raise RuntimeError("Simulated failure")
        assert os.environ["LLAMA_API_KEY"] == original
    assert len(sessions) == 2


def test_refuse_to_run_an_open_local_listener(monkeypatch, tmp_path):
    monkeypatch.delenv("LLAMA_API_KEY", raising=False)

    @contextmanager
    def open_listener(*args, **kwargs):
        transport = httpx.MockTransport(lambda _: httpx.Response(200))
        with httpx.Client(base_url="http://127.0.0.1", transport=transport) as client:
            yield client

    monkeypatch.setattr(loopback, "server", open_listener)
    with pytest.raises(ValueError, match="Authentication"):
        with loopback.session(tmp_path, tmp_path, tmp_path):
            pytest.fail("An unauthenticated listener must not receive tasks")
    assert "LLAMA_API_KEY" not in os.environ
