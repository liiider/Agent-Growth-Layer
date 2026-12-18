from uuid import uuid4

from fastapi.testclient import TestClient

from server.config import get_settings
from server.main import app

SCOPE = {"agent_id": "ci", "domain": "software_engineering", "intent": "code_change"}


def test_feedback_is_accessible_only_via_scoped_read(monkeypatch):
    token = uuid4().hex
    monkeypatch.setenv("AGL_AUDIT_TOKEN", token)
    get_settings.cache_clear()
    client = TestClient(app)
    headers = {"Authorization": "Bearer " + token}
    experience_id = client.post(
        "/v1/experiences",
        json={
            **SCOPE,
            "user_input": "Run tests",
            "agent_output": "One failed.",
            "result_status": "failed",
        },
    ).json()["experience_id"]
    correction = {
        "experience_id": experience_id,
        "feedback_type": "human_corrected",
        "content": "Retain the failing test and its exit code.",
    }
    feedback_id = client.post("/v1/feedback", json=correction).json()["feedback_id"]
    audit = client.get("/v1/audit/experience/" + experience_id, params=SCOPE, headers=headers)
    assert audit.status_code == 200
    assert correction["content"] not in audit.text
    assert audit.json()["sources"]["feedback"][0]["id"] == feedback_id
    path = "/v1/feedback/" + feedback_id
    assert client.get(path, params=SCOPE).status_code == 401
    assert client.get(path, headers=headers).status_code == 422
    wrong = {**SCOPE, "agent_id": "other"}
    assert client.get(path, headers=headers, params=wrong).status_code == 404
    saved = client.get(path, headers=headers, params=SCOPE).json()
    assert all(saved[key] == val for key, val in correction.items())


def test_two_offline_apps_do_not_share_learning_or_environment(tmp_path):
    from server.config import Settings
    from server.main import create_app

    for name in ("project-one", "project-two"):
        url = f"sqlite:///{tmp_path / name}"
        instance = create_app(Settings(database_url=url, llm_provider="deterministic"))
        with TestClient(instance) as local:
            assert not local.get("/v1/cognitions").json()
            local.post(
                "/v1/experiences",
                json={
                    **SCOPE,
                    "user_input": "Run tests",
                    "agent_output": "One failed.",
                },
            ).raise_for_status()
            assert len(local.get("/v1/cognitions").json()) == 1


def test_validation_errors_never_echo_the_entire_experience():
    response = TestClient(app).post(
        "/v1/experiences",
        json={
            **SCOPE,
            "task_id": "missing-run",
            "user_input": "private-customer-message",
            "agent_output": "private-output",
            "metadata": {"confidential": "private-data"},
        },
    )
    assert response.status_code == 422 and "task_id" in response.text
    assert "private-" not in response.text and "confidential" not in response.text


def test_audit_cannot_serve_a_free_text_result_as_a_status():
    client = TestClient(app)
    request = {
        **SCOPE,
        "user_input": "Run project checks",
        "agent_output": "Done.",
        "result_status": "private-details-not-a-status",
    }
    exp_id = client.post("/v1/experiences", json=request).json()["experience_id"]
    audit = client.get("/v1/audit/experience/" + exp_id)
    assert "private-" not in audit.text
    assert audit.json()["sources"]["experiences"][0]["result_status"] == "unknown"
