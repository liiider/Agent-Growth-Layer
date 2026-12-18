import json
from pathlib import Path

import httpx
from agent_growth import AgentGrowthClient, Guidance

FIXTURES = Path(__file__).parent / "fixtures"
RESPONSE = json.loads((FIXTURES / "guidance.json").read_text(encoding="utf-8"))
SCOPE = {"agent_id": "support", "domain": "customer_support", "intent": "refund"}
TASK = {**SCOPE, "task_id": "order-check", "run_id": "attempt-1"}


def test_exact_constraint_repeats_render_once_without_merging_exceptions():
    skill = {
        "name": "Refunds",
        "instructions": ["Check order.", "Check order.", "Refund with proof.", "Do not refund."],
        "constraints": ["Do not refund.", "Do not refund."],
        "evidence_refs": ["one", "two"],
    }
    prompt = Guidance({"verified_skills": [skill]}).to_prompt()
    assert prompt.count("Check order.") == prompt.count("Do not refund.") == 1
    assert "Refund with proof.\nConstraints:\n- Do not refund.\nEvidence:\n- one\n- two" in prompt
    assert len(skill["instructions"]) == 4


def test_python_retains_the_shared_response_and_forwards_confirmations(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(200, json=RESPONSE, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    client = AgentGrowthClient("http://example.test")
    guide = client.get_guidance(**TASK, event_id="guide")
    assert guide.id == guide.guidance_id == RESPONSE["id"]
    assert guide.task_id == TASK["task_id"] and guide.run_id == TASK["run_id"]
    assert guide.rules == RESPONSE["rules"]
    assert guide.policy_version == RESPONSE["policy_version"]
    expected = (FIXTURES / "guidance_prompt.txt").read_text(encoding="utf-8").rstrip()
    assert guide.to_prompt() == expected
    assert calls[0][1]["json"]["event_id"] == "guide"
    confirmed = [{"id": "skill_b", "version": "0.1.1"}]
    client.experiences.create(
        **TASK,
        guidance_id=guide.id,
        event_id="result",
        injected_rules=confirmed,
        execution_refs=["test-1"],
        user_input="Question",
        agent_output="Response",
    )
    assert calls[-1][1]["json"]["injected_rules"] == confirmed
    assert calls[-1][1]["json"]["guidance_id"] == guide.id
    client.experiences.create(
        **TASK,
        guidance_id=guide.id,
        user_input="Question",
        agent_output="Response",
    )
    assert "injected_rules" not in calls[-1][1]["json"]
    client.experiences.create(
        **TASK,
        guidance_id=guide.id,
        user_input="Question",
        agent_output="Response",
        injected_rules=[],
    )
    assert calls[-1][1]["json"]["injected_rules"] == []
    client.skills.run_exam(
        "skill_b",
        score=1,
        reviewer="tester",
        rationale="Recorded output meets criteria.",
        skill_version="0.1.1",
        case_version="1",
        require_human_review=True,
        cases=[{"input": "Refund?", "expected_behavior": ["ask"], "actual_output": "Ask."}],
    )
    assert calls[-1][1]["json"]["require_human_review"] is True
    client.reviews.create(
        object_type="skill",
        object_id="skill_b",
        decision="approve",
        reviewer="review",
        skill_version="0.1.1",
        exam_id="exam_1",
    )
    assert calls[-1][1]["json"]["exam_id"] == "exam_1"
    client.audit.get("run", "attempt-1", **SCOPE)
    assert calls[-1][1]["params"] == SCOPE


def test_legacy_construction_never_fabricates_an_id():
    guide = Guidance({"seed_skills": []})
    assert guide.id is None and guide.rules == []
    assert "Seed Skills:\nNone." in guide.to_prompt()


def test_legacy_scores_render_like_the_typescript_client_at_rounding_boundaries():
    for score, expected in [(0.625, "0.63"), (0.855, "0.85"), (0.875, "0.88"), (1, "1.00")]:
        guide = Guidance({"verified_skills": [{"name": "Earlier rule", "exam_score": score}]})
        assert f"[Verified, exam score: {expected}]" in guide.to_prompt()


def test_python_audit_token_only_goes_to_evidence_reads(monkeypatch):
    from uuid import uuid4

    calls = []
    token = uuid4().hex

    def request(method, url, **kwargs):
        calls.append((url, kwargs))
        return httpx.Response(200, json={}, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    client = AgentGrowthClient("http://example.test", audit_token=token)
    client.experiences.get("exp_1")
    client.feedback.create(experience_id="exp_1", feedback_type="task_failed", content="Failed.")
    client.audit.feedback("fb_1", **SCOPE)
    client.audit.exam_evidence("skill_1", "exam_1")
    client.audit.version("skill_1", "0.1.0")
    client.audit.summary(**SCOPE)
    client.audit.migrations(**SCOPE)
    assert all(token not in str(call) for call in calls[:2])
    for url, kwargs in calls[2:]:
        assert token not in url
        assert kwargs["headers"] == {"Authorization": "Bearer " + token}
    assert calls[-1][0].endswith("/v1/audit/migrations") and calls[-1][1]["params"] == SCOPE
