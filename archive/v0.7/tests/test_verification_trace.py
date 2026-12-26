import json
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def test_verification_trace_checks_host_confirmation_and_history(tmp_path):
    from scripts.verify_trace import DIRECTIVE, PYTEST_ARGS, record, validate

    calls = []

    def execute(target, directory):
        calls.append(target)
        return {
            "command": "python " + " ".join([*PYTEST_ARGS, target]),
            "exit_code": 0 if len(calls) == 1 else 1,
            "summary": "2 passed" if len(calls) == 1 else "1 failed",
            "failures": []
            if len(calls) == 1
            else ["test_feedback_is_accessible_only_via_scoped_read"],
        }

    report = record(tmp_path / "trial", execute)
    assert len(calls) == 2 and report["outcome"]["exit_code"] == 1
    assert report["correction_id"] and report["original"]["procedure"] == [DIRECTIVE]
    assert report["returned_count"] > 1
    validate(report)
    with pytest.raises(ValueError, match="injection"):
        validate({**report, "injected_rules": []})
    with pytest.raises(FileExistsError):
        record(tmp_path / "trial", execute)


@pytest.mark.parametrize(("name", "code"), [("failed", 1), ("passed", 0)])
def test_archived_verification_trace_is_replayable(name, code):
    from scripts.verify_trace import validate

    path = Path("docs/testing/v0.3.1") / f"trace-{name}.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    validate(report)
    assert report["outcome"]["exit_code"] == code
    with pytest.raises(ValueError, match="digest"):
        validate({**report, "execution_refs": ["unexpected"]})


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("original", "procedure", ["Assume the tests passed."]),
        ("original", "constraints", ["Hide failures."]),
        ("selection", "task_id", "different-task"),
        ("selection", "position", 8),
        ("control", "exit_code", 1),
        ("control", "command", "python -m pytest another_test.py"),
    ],
)
def test_trace_rejects_mismatched_prompt_task_or_control(section, field, value):
    from scripts.verify_trace import validate

    path = Path("docs/testing/v0.3.1/trace-failed.json")
    report = json.loads(path.read_text(encoding="utf-8"))
    report[section][field] = value
    with pytest.raises(ValueError):
        validate(report)


def test_trace_rejects_inconsistent_test_results_even_with_recomputed_digest():
    from scripts.verify_trace import validate
    from server.storage.events import digest

    path = Path("docs/testing/v0.3.1/trace-failed.json")
    report = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        validate({**report, "feedback_refs": [None], "correction_id": None})
    outcome = {**report["outcome"], "exit_code": 0}
    with pytest.raises(ValueError):
        validate({**report, "outcome": outcome, "execution_refs": [digest(outcome)]})


def test_local_verifier_can_inspect_a_protected_service(monkeypatch, capsys):
    from scripts.verify_local_mvp import LocalMvpVerifier
    from server.config import get_settings
    from server.main import app

    token = uuid4().hex
    monkeypatch.setenv("AGL_AUDIT_TOKEN", token)
    get_settings.cache_clear()
    verifier = LocalMvpVerifier("http://127.0.0.1:8000", poll_interval_seconds=0)
    verifier.client.close()
    with TestClient(app) as client:
        verifier.client = client
        verifier.run()
    output = capsys.readouterr().out
    assert "Local MVP verification passed" in output and token not in output


def test_local_verifier_does_not_send_environment_secrets_to_other_hosts(monkeypatch):
    from scripts.verify_local_mvp import LocalMvpVerifier

    monkeypatch.setenv("AGL_AUDIT_TOKEN", uuid4().hex)
    verifier = LocalMvpVerifier("https://example.test")
    try:
        assert not verifier.audit_token
    finally:
        verifier.client.close()
