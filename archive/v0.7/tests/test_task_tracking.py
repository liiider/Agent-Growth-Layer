from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from server.main import app

SCOPE = {"agent_id": "support", "domain": "customer_support", "intent": "refund"}
TASK = {**SCOPE, "task_id": "order-check", "run_id": "attempt-1"}
OUTCOME = {"user_input": "private-question", "agent_output": "private-response"}


def test_guidance_retransmission_and_task_retry_are_distinct() -> None:
    client = TestClient(app)
    request = {**TASK, "context": {"message": "private-question"}, "event_id": "request1"}
    first = client.post("/v1/guidance", json=request).json()
    assert first["task_id"] == TASK["task_id"]
    assert first["run_id"] == TASK["run_id"]
    assert first["policy_version"]
    assert first["id"].startswith("guide_")
    rules = first["rules"]
    assert [item["id"] for item in rules] == [
        item["id"] for item in first["guidance"]["seed_skills"]
    ]
    for index, rule in enumerate(rules):
        assert rule["position"] == index
        assert rule["version"] and rule["reason"] and rule["layer"] == "seed"
    assert client.post("/v1/guidance", json=request).json() == first
    for change in (
        {"context": {"message": "new"}},
        {"task_id": "another-task"},
        {"run_id": "attempt-2"},
    ):
        assert client.post("/v1/guidance", json={**request, **change}).status_code == 409
    retry = {**TASK, "run_id": "attempt-2"}
    second = client.post("/v1/guidance", json=retry).json()
    assert second["id"] != first["id"]
    assert client.post("/v1/guidance", json=retry).json() == second
    other = client.post("/v1/guidance", json={**request, "agent_id": "other"}).json()
    assert other["id"] != first["id"]
    assert (
        client.get("/v1/audit/run/attempt-1", params=SCOPE).json()["sources"]["guidance"][0]["id"]
        == first["id"]
    )
    assert client.get("/v1/audit/run/attempt-1").status_code == 422


def test_linked_failure_feedback_and_reextraction_preserve_private_history() -> None:
    client = TestClient(app)
    guide = client.post("/v1/guidance", json=TASK).json()
    ref = {key: guide["rules"][0][key] for key in ("id", "version")}
    request = {
        **TASK,
        **OUTCOME,
        "guidance_id": guide["id"],
        "event_id": "failure",
        "injected_rules": [ref],
        "result_status": "failed",
        "execution_refs": ["test_run_123"],
        "metadata": {"private-metadata": "not-for-audit"},
    }
    created = client.post("/v1/experiences", json=request).json()
    experience = "/v1/experiences/" + created["experience_id"]
    row = client.get(experience).json()
    assert row["injected_rules"] == [ref]
    assert row["execution_refs"] == ["test_run_123"]
    assert row["guidance_id"] == guide["id"]
    assert row["run_id"] == TASK["run_id"]
    assert client.post("/v1/experiences", json=request).json() == created
    assert client.get(experience).json()["cognition_ids"] == row["cognition_ids"]
    for change in ({"agent_output": "changed"}, {"event_id": "different"}):
        assert client.post("/v1/experiences", json={**request, **change}).status_code == 409
    feedback = {
        "experience_id": row["id"],
        "event_id": "correction",
        "feedback_type": "human_corrected",
        "content": "private-correction",
    }
    recorded = client.post("/v1/feedback", json=feedback).json()
    assert client.post("/v1/feedback", json=feedback).json() == recorded
    for change in ({"content": "changed"}, {"event_id": "failure"}):
        assert client.post("/v1/feedback", json={**feedback, **change}).status_code == 409
    old_id = row["cognition_ids"][0]
    retry = client.post(experience + "/extract", json={"event_id": "retry"})
    assert retry.status_code == 200
    new_ids = client.get(experience).json()["cognition_ids"]
    assert len(new_ids) == 1 and old_id not in new_ids
    assert client.post(experience + "/extract", json={"event_id": "retry"}).json() == retry.json()
    assert client.get(experience).json()["cognition_ids"] == new_ids
    assert client.get("/v1/cognitions/" + old_id).json()["status"] == "deprecated"
    for kind, key in [("experience", row["id"]), ("guidance", guide["id"]), ("run", "attempt-1")]:
        audit = client.get(f"/v1/audit/{kind}/{key}", params=SCOPE)
        assert audit.status_code == 200
        assert "private-" not in audit.text
        sources = audit.json()["sources"]
        assert sources["guidance"][0]["rules"] == guide["rules"]
        assert sources["experiences"][0]["injected_rules"] == [ref]
        assert sources["experiences"][0]["result_status"] == "failed"
        assert [item["id"] for item in sources["feedback"]] == [recorded["feedback_id"]]
        assert {c["id"] for c in sources["cognitions"]} == {old_id, *new_ids}
        wrong_scope = {**SCOPE, "domain": "other"}
        assert client.get(f"/v1/audit/{kind}/{key}", params=wrong_scope).status_code == 404


def test_missing_confirmation_is_unknown_and_legacy_records_count_separately() -> None:
    client = TestClient(app)
    for index, injection in enumerate([{}, {"injected_rules": []}]):
        task = {**TASK, "run_id": f"try-{index}"}
        guide = client.post("/v1/guidance", json=task).json()
        request = {**task, **OUTCOME, "guidance_id": guide["id"], **injection}
        created = client.post("/v1/experiences", json=request).json()
        assert client.post("/v1/experiences", json=request).json() == created
        row = client.get("/v1/experiences/" + created["experience_id"]).json()
        assert row["injected_rules"] == injection.get("injected_rules")
    legacy = client.post("/v1/experiences", json={**SCOPE, **OUTCOME}).json()
    assert client.get("/v1/experiences/" + legacy["experience_id"]).json()["run_id"] is None
    counts = client.get("/v1/audit/summary", params=SCOPE).json()
    assert counts == {"linked": 2, "unlinked": 1, "injection_unknown": 1, "confirmed": 1}


@pytest.mark.parametrize("field", ["task_id", "run_id", "agent_id", "domain", "intent"])
def test_experience_cannot_forge_guidance_links(field: str) -> None:
    client = TestClient(app)
    guide = client.post("/v1/guidance", json=TASK).json()
    request = {**TASK, **OUTCOME, "guidance_id": guide["id"], field: "other"}
    assert client.post("/v1/experiences", json=request).status_code == 409


def test_partial_links_forged_injections_and_unsafe_references_are_rejected() -> None:
    client = TestClient(app)
    for field in ("run_id", "task_id"):
        assert client.post("/v1/guidance", json={**SCOPE, field: "partial"}).status_code == 422
    guide = client.post("/v1/guidance", json=TASK).json()
    rule = guide["rules"][0]
    request = {**TASK, **OUTCOME, "guidance_id": guide["id"]}
    for extra in (
        {"injected_rules": [{"id": "other", "version": rule["version"]}]},
        {"injected_rules": [{"id": rule["id"], "version": "future"}]},
        {"guidance_id": "missing"},
    ):
        assert client.post("/v1/experiences", json={**request, **extra}).status_code == 409
    for extra in (
        {"guidance_id": None},
        {"injected_rules": [{"id": rule["id"]}]},
        {"execution_refs": ["https://example.org/log?secret=abc"]},
        {"event_id": " "},
    ):
        assert client.post("/v1/experiences", json={**request, **extra}).status_code == 422
    unknown = {**SCOPE, **OUTCOME, "injected_rules": []}
    assert client.post("/v1/experiences", json=unknown).status_code == 422


def test_simultaneous_submissions_do_not_queue_duplicate_extractions() -> None:
    with TestClient(app) as client:
        payload = {**SCOPE, **OUTCOME, "event_id": "network-at-least-once"}
        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(
                pool.map(lambda _: client.post("/v1/experiences", json=payload), range(4))
            )
        assert all(response.status_code == 200 for response in responses)
        assert len({response.json()["experience_id"] for response in responses}) == 1
        assert len(client.get("/v1/cognitions").json()) == 1


def test_audit_can_require_a_local_read_token(monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    from server.config import get_settings

    token = uuid4().hex
    monkeypatch.setenv("AGL_AUDIT_TOKEN", token)
    get_settings.cache_clear()
    client = TestClient(app)
    guide = client.post("/v1/guidance", json=TASK).json()
    for url in ("/v1/audit/summary", "/v1/audit/guidance/" + guide["id"]):
        assert client.get(url, params=SCOPE).status_code == 401
        wrong = {"Authorization": "Bearer wrong"}
        assert client.get(url, params=SCOPE, headers=wrong).status_code == 401
        headers = {"Authorization": f"Bearer {token}"}
        response = client.get(url, params=SCOPE, headers=headers)
        assert response.status_code == 200
        assert token not in response.text
