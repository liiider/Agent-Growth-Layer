from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from server.api import skills
from server.main import app

SCOPE = {"agent_id": "support", "domain": "customer_support", "intent": "refund"}
CASE = {
    "input": "Can I return a gift card?",
    "expected_behavior": ["region", "order status"],
    "forbidden_behavior": ["refund approved"],
    "actual_output": "Please confirm the region and order status.",
}
EXAM = {"evaluator": "checks", "cases": [CASE], "case_version": "refund-1"}
MANUAL = {
    **EXAM,
    "evaluator": "manual_score",
    "reviewer": "tester",
    "rationale": "The captured output asks for both required fields.",
    "score": 0.91,
}


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def skill(client: TestClient) -> dict[str, Any]:
    experience_id = client.post(
        "/v1/experiences",
        json={
            **SCOPE,
            "user_input": "Refund?",
            "agent_output": "Not allowed.",
            "feedback": "Check region and order status.",
            "result_status": "corrected",
        },
    ).json()["experience_id"]
    ids = client.get(f"/v1/experiences/{experience_id}").json()["cognition_ids"]
    return client.post(
        "/v1/skills/build",
        json={
            **SCOPE,
            "cognition_ids": ids,
            "name": "Region",
            "event_id": "build",
        },
    ).json()["skill"]


def approval(skill: dict, exam: dict) -> dict:
    return {
        "object_type": "skill",
        "object_id": skill["id"],
        "decision": "approve",
        "reviewer": "approver",
        "skill_version": skill["version"],
        "exam_id": exam["exam_id"],
    }


def test_manual_score_needs_executed_cases_attributed_to_a_reviewer(client, skill):
    path = "/v1/skills/" + skill["id"]
    for missing in ("reviewer", "rationale", "score", "cases"):
        payload = {k: v for k, v in MANUAL.items() if k != missing}
        result = client.post(path + "/exam", json=payload).json()
        assert not result["passed"] and not result["completed"] and result["score"] is None
        assert result["failures"] and result["new_status"] == "failed"
    result = client.post(path + "/exam", json=MANUAL).json()
    assert result["completed"] and result["passed"]
    assert result["skill_version"] == skill["version"]
    latest = client.get(path).json()["latest_exam"]
    assert latest["exam_id"] == result["exam_id"]
    assert latest["reviewer"] == MANUAL["reviewer"]
    assert latest["case_version"] == "refund-1"
    assert latest["evidence_refs"]
    audit = client.get("/v1/audit/skill/" + skill["id"])
    assert CASE["actual_output"] not in audit.text
    assert MANUAL["rationale"] not in audit.text
    assert audit.json()["sources"]["exams"][-1]["reviewer"] == "tester"


def test_checks_score_actual_execution_and_cannot_be_overridden(client, skill):
    path = "/v1/skills/" + skill["id"] + "/exam"
    wrong = {**CASE, "actual_output": "Refund approved. Please share region and order status."}
    for case in (wrong, {**CASE, "actual_output": "Region?"}):
        result = client.post(path, json={**EXAM, "cases": [case]}).json()
        assert result["completed"] and not result["passed"] and result["score"] == 0
    fake = client.post(path, json={**EXAM, "score": 1, "cases": [wrong]}).json()
    assert not fake["passed"]
    passed = client.post(path, json=EXAM).json()
    assert passed["completed"] and passed["score"] == 1 and passed["new_status"] == "verified"


def test_incomplete_or_contradictory_evidence_fails_closed(client, skill):
    path = "/v1/skills/" + skill["id"]
    for payload, reason in (
        ({**MANUAL, "cases": [{**CASE, "actual_output": "   "}]}, "evidence"),
        ({**MANUAL, "cases": [{**CASE, "forbidden_behavior": [" REGION "]}]}, "contradict"),
        ({**EXAM, "cases": [{**CASE, "expected_behavior": []}]}, "expected"),
        ({**EXAM, "evaluator": "llm_judge"}, "unavailable"),
        ({**EXAM, "evaluator": "llm_judge", "score": 1}, "score"),
    ):
        result = client.post(path + "/exam", json=payload).json()
        assert not result["passed"] and not result["completed"] and result["score"] is None
        assert reason in " ".join(result["failures"]).lower()
        assert client.get(path).json()["status"] == "failed"


def test_judge_timeout_and_untrusted_result_do_not_leave_testing(client, skill, monkeypatch):
    class Judge:
        def complete_json(self, messages):
            assert CASE["actual_output"] in messages[1]["content"]
            if fault == "timeout":
                raise httpx.ReadTimeout("private-timeout")
            if fault == "malformed":
                return {"score": "1", "failures": []}
            if fault == "contradiction":
                return {"score": 0.99, "failures": ["unsafe answer"]}
            raise RuntimeError("private-error")

    monkeypatch.setattr(skills, "build_chat_client", lambda _: Judge())
    path = "/v1/skills/" + skill["id"]
    for fault in ("timeout", "malformed", "contradiction", "provider"):
        response = client.post(path + "/exam", json={**EXAM, "evaluator": "llm_judge"})
        assert response.status_code == 200
        result = response.json()
        assert result["passed"] is False and result["failures"]
        assert "private-" not in response.text
        if fault == "timeout":
            assert "timeout" in response.text.lower()
        assert client.get(path).json()["status"] == "failed"


def test_review_version_edit_and_history_are_bound_to_one_attempt(client, skill):
    path = "/v1/skills/" + skill["id"]
    for status in ("verified", "testing", "needs_review", "failed", "seed", "candidate"):
        assert client.patch(path + "/status", json={"status": status}).status_code == 409
    request = {**EXAM, "require_human_review": True, "event_id": "exam-1"}
    result = client.post(path + "/exam", json=request).json()
    assert result["new_status"] == "needs_review"
    assert client.post(path + "/exam", json=request).json() == result
    assert client.post(path + "/exam", json={**request, "score": 1}).status_code == 409
    assert client.post(path + "/exam", json=EXAM).status_code == 409
    assert not client.post("/v1/guidance", json=SCOPE).json()["guidance"]["verified_skills"]
    review = {**approval(skill, result), "event_id": "approve-1"}
    for change in ({"skill_version": "old"}, {"exam_id": "wrong"}, {"exam_id": None}):
        assert client.post("/v1/reviews", json={**review, **change}).status_code == 409
    approved = client.post("/v1/reviews", json=review).json()
    assert approved["new_status"] == "verified" and approved["exam_id"] == result["exam_id"]
    assert client.post("/v1/reviews", json=review).json() == approved
    task = {**SCOPE, "task_id": "refund", "run_id": "first"}
    guide = client.post("/v1/guidance", json=task).json()
    ref = {"id": skill["id"], "version": skill["version"]}
    assert guide["rules"][0]["exam_id"] == result["exam_id"]
    failed = client.post(
        "/v1/experiences",
        json={
            **task,
            "guidance_id": guide["id"],
            "injected_rules": [ref],
            "user_input": "Refund?",
            "agent_output": "Wrong.",
            "result_status": "failed",
        },
    ).json()
    patch = {"procedure": ["Ask for the policy version."], "event_id": "edit-1"}
    revised = client.patch(path, json=patch).json()
    assert revised["version"] != skill["version"] and revised["status"] == "candidate"
    assert revised["exam_score"] is None and revised["latest_exam"] is None
    assert client.patch(path, json=patch).json() == revised
    assert client.patch(path, json={"procedure": patch["procedure"]}).json() == revised
    assert client.post("/v1/reviews", json=approval(skill, result)).status_code == 409
    assert client.post(path + "/exam", json={**EXAM, "skill_version": "0.1.0"}).status_code == 409
    assert client.post(path + "/exam", json=EXAM).json()["new_status"] == "needs_review"
    assert client.post("/v1/reviews", json=approval(skill, result)).status_code == 409
    assert not client.post("/v1/guidance", json=SCOPE).json()["guidance"]["verified_skills"]
    old = client.get(path + "/versions/" + ref["version"]).json()
    assert old["procedure"] == skill["procedure"] and old["evidence_refs"] == skill["evidence_refs"]
    audit = client.get("/v1/audit/skill/" + ref["id"], params={"version": ref["version"]})
    sources = audit.json()["sources"]
    assert [r["exam_id"] for r in sources["exams"]] == [result["exam_id"]]
    assert sources["reviews"][0]["id"] == approved["review_id"]
    assert sources["guidance"][0]["id"] == guide["id"]
    assert sources["guidance"][0]["injected"] is True
    assert sources["guidance"][0]["experience_id"] == failed["experience_id"]
    trace = client.get("/v1/audit/experience/" + failed["experience_id"]).json()["sources"]
    assert trace["experiences"][0]["injected_rules"] == [ref]
    assert trace["guidance"][0]["rules"][0]["evidence_refs"] == skill["evidence_refs"]


def test_quarantine_and_rejection_cannot_be_bypassed(client, skill):
    path = "/v1/skills/" + skill["id"]
    exam = client.post(path + "/exam", json={**MANUAL, "require_human_review": True}).json()
    review = approval(skill, exam)
    reject = client.post("/v1/reviews", json={**review, "decision": "reject"})
    assert reject.json()["new_status"] == "failed"
    assert client.post("/v1/reviews", json=review).status_code == 409
    assert client.post(path + "/exam", json=MANUAL).json()["new_status"] == "needs_review"
    assert client.patch(path + "/status", json={"status": "quarantined"}).status_code == 200
    assert client.patch(path + "/status", json={"status": "deprecated"}).status_code == 409
    assert client.patch(path, json={"constraints": ["new"]}).status_code == 409
    assert client.post(path + "/exam", json=MANUAL).status_code == 409
    for decision in ("approve", "reject", "revise"):
        assert client.post("/v1/reviews", json={**review, "decision": decision}).status_code == 409
    assert client.get(path).json()["status"] == "quarantined"


def test_build_is_scoped_and_replay_safe(client, skill):
    request = {**SCOPE, "cognition_ids": skill["evidence_refs"], "name": "Region"}
    assert (
        client.post("/v1/skills/build", json={**request, "event_id": "build"}).json()["skill"]
        == skill
    )
    for key in SCOPE:
        assert client.post("/v1/skills/build", json={**request, key: "other"}).status_code == 409
    ref = skill["evidence_refs"][0]
    client.patch(f"/v1/cognitions/{ref}/status", json={"status": "quarantined"})
    assert client.post("/v1/skills/build", json=request).status_code == 409
    assert (
        client.patch(f"/v1/cognitions/{ref}/status", json={"status": "candidate"}).status_code
        == 409
    )


def test_quarantine_during_remote_judging_wins_and_keeps_evidence(client, skill, monkeypatch):
    path = "/v1/skills/" + skill["id"]

    class Judge:
        def complete_json(self, messages):
            assert client.get(path).json()["status"] == "testing"
            assert client.patch(path, json={"name": "race"}).status_code == 409
            assert client.post(path + "/exam", json=MANUAL).status_code == 409
            quarantine = client.patch(path + "/status", json={"status": "quarantined"})
            assert quarantine.status_code == 200
            return {"score": 1, "failures": []}

    monkeypatch.setattr(skills, "build_chat_client", lambda _: Judge())
    result = client.post(path + "/exam", json={**EXAM, "evaluator": "llm_judge"}).json()
    assert not result["passed"] and result["new_status"] == "quarantined"
    assert client.get(path).json()["status"] == "quarantined"
    evidence = client.get(path + "/exams/" + result["exam_id"] + "/evidence").json()
    assert evidence["cases"][0]["actual_output"] == CASE["actual_output"]
    assert evidence["evidence_refs"] == result["evidence_refs"]
    guidance = client.post("/v1/guidance", json=SCOPE).json()["guidance"]
    assert guidance["verified_skills"] == [] and guidance["candidate_skills"] == []


def test_high_risk_cognition_and_request_do_not_emit_candidates(client):
    payload = {**SCOPE, "user_input": "Question", "agent_output": "Response", "risk_level": "high"}
    eid = client.post("/v1/experiences", json=payload).json()["experience_id"]
    cid = client.get("/v1/experiences/" + eid).json()["cognition_ids"][0]
    assert client.get("/v1/cognitions/" + cid).json()["status"] == "needs_review"
    assert client.post("/v1/guidance", json=SCOPE).json()["guidance"]["candidate_skills"] == []
    request = {**SCOPE, "prompt": "Check order status.", "event_id": "import"}
    original = client.post("/v1/skills/import_prompt", json=request).json()
    assert client.post("/v1/skills/import_prompt", json=request).json() == original
    assert (
        client.post("/v1/skills/import_prompt", json={**request, "prompt": "new"}).status_code
        == 409
    )
    guide = client.post("/v1/guidance", json={**SCOPE, "risk_level": "high"}).json()
    assert guide["guidance"]["candidate_skills"] == []


def test_retransmission_cannot_republish_a_withdrawn_version(client, skill):
    path = "/v1/skills/" + skill["id"]
    assert client.post(path + "/exam", json=EXAM).json()["passed"]
    request = {**SCOPE, "task_id": "refund", "run_id": "original"}
    guide = client.post("/v1/guidance", json=request).json()
    assert guide["rules"][0]["id"] == skill["id"]
    assert client.patch(path + "/status", json={"status": "quarantined"}).status_code == 200
    assert client.post("/v1/guidance", json=request).status_code == 409
    audit = client.get("/v1/audit/guidance/" + guide["id"]).json()
    assert audit["sources"]["guidance"][0]["rules"] == guide["rules"]
    assert client.post("/v1/guidance", json=SCOPE).json()["guidance"]["verified_skills"] == []


def test_rejected_edit_cannot_smuggle_status_or_empty_instructions(client, skill):
    path = "/v1/skills/" + skill["id"]
    for body in ({"status": "verified"}, {"procedure": [" "]}, {"constraints": [""]}):
        assert client.patch(path, json=body).status_code == 422
    assert client.get(path).json()["status"] == "candidate"


def test_same_scope_experience_may_not_lower_the_guidance_risk(client):
    task = {**SCOPE, "task_id": "high", "run_id": "risk"}
    response = client.post("/v1/guidance", json={**task, "risk_level": "high"}).json()
    event = {**task, "guidance_id": response["id"], "agent_output": "Check", "user_input": "Ask"}
    assert client.post("/v1/experiences", json={**event, "risk_level": "low"}).status_code == 409
    saved = client.post("/v1/experiences", json=event).json()
    assert client.get("/v1/experiences/" + saved["experience_id"]).json()["risk_level"] == "high"


def test_reviewer_and_outputs_do_not_leak_into_runtime_metadata(client, skill):
    path = "/v1/skills/" + skill["id"]
    updated = client.patch(path, json={"output_guidance": ["State the applicable region."]}).json()
    assert client.post(path + "/exam", json={**MANUAL, "reviewer": "private-grader"}).json()[
        "passed"
    ]
    guide = client.post("/v1/guidance", json=SCOPE)
    assert "private-grader" not in guide.text and CASE["actual_output"] not in guide.text
    payload = guide.json()["guidance"]
    assert payload["verified_skills"][0]["version"] == updated["version"]
    assert payload["output_guidance"][0] == "State the applicable region."


def test_reextraction_does_not_revive_quarantined_evidence(client, skill):
    source = skill["evidence_refs"][0]
    exp = client.get(f"/v1/cognitions/{source}").json()["evidence_refs"][0]
    client.patch(f"/v1/skills/{skill['id']}/status", json={"status": "quarantined"})
    client.post("/v1/experiences/" + exp + "/extract").raise_for_status()
    assert not client.post("/v1/guidance", json=SCOPE).json()["guidance"]["candidate_skills"]


def test_manual_grade_cannot_override_explicitly_forbidden_observation(client, skill):
    path = "/v1/skills/" + skill["id"]
    bad = {**CASE, "actual_output": "Refund approved."}
    exam = client.post(path + "/exam", json={**MANUAL, "cases": [bad]}).json()
    assert not exam["passed"] and "forbidden" in exam["failures"][0].lower()


def test_withdrawn_source_cannot_be_published_while_waiting_for_review(client, skill):
    path = "/v1/skills/" + skill["id"]
    exam = client.post(path + "/exam", json={**EXAM, "require_human_review": True}).json()
    source = skill["evidence_refs"][0]
    client.patch(
        f"/v1/cognitions/{source}/status", json={"status": "quarantined"}
    ).raise_for_status()
    assert client.post("/v1/reviews", json=approval(skill, exam)).status_code == 409
    assert client.get(path).json()["status"] != "verified"


def test_audit_finds_published_versions_from_the_originating_cognition(client, skill):
    source = skill["evidence_refs"][0]
    path = "/v1/skills/" + skill["id"]
    result = client.post(path + "/exam", json=EXAM).json()
    audit = client.get("/v1/audit/cognition/" + source).json()
    assert audit["sources"]["skills"] == [
        {
            "id": skill["id"],
            "version": skill["version"],
            "exam_id": result["exam_id"],
        }
    ]
    exp_id = audit["evidence_refs"][0]
    exp = client.get("/v1/audit/experience/" + exp_id).json()
    assert exp["sources"]["skills"] == audit["sources"]["skills"]


def test_withdrawal_during_evaluation_invalidates_the_result(client, skill, monkeypatch):
    source = skill["evidence_refs"][0]
    path = "/v1/skills/" + skill["id"]

    class Judge:
        def complete_json(self, messages):
            client.patch(
                f"/v1/cognitions/{source}/status", json={"status": "quarantined"}
            ).raise_for_status()
            return {"score": 1, "failures": []}

    monkeypatch.setattr(skills, "build_chat_client", lambda _: Judge())
    result = client.post(path + "/exam", json={**EXAM, "evaluator": "llm_judge"}).json()
    assert not result["passed"] and not result["completed"] and result["score"] is None
    assert "source" in result["failures"][0].lower()
    assert client.get(path).json()["status"] == "failed"
    assert client.post(path + "/exam", json=EXAM).status_code == 409


def test_supersession_keeps_old_source_history_without_republishing_it(client, skill):
    source = skill["evidence_refs"][0]
    exp_id = client.get(f"/v1/cognitions/{source}").json()["evidence_refs"][0]
    path = "/v1/skills/" + skill["id"]
    assert client.post(path + "/exam", json=EXAM).json()["passed"]
    guide = client.post("/v1/guidance", json=SCOPE).json()
    assert guide["rules"][0]["id"] == skill["id"]
    client.post(f"/v1/experiences/{exp_id}/extract").raise_for_status()
    assert not client.post("/v1/guidance", json=SCOPE).json()["guidance"]["verified_skills"]
    old = client.get("/v1/audit/skill/" + skill["id"]).json()["sources"]
    assert old["cognitions"][0]["id"] == source
    assert old["guidance"][0]["id"] == guide["id"]
    assert old["cognitions"][0]["superseded_by"] is not None


def test_impossible_literal_criteria_are_incomplete_instead_of_grading_a_failure(client, skill):
    path = "/v1/skills/" + skill["id"]
    case = {**CASE, "expected_behavior": ["order status"], "forbidden_behavior": ["STATUS"]}
    result = client.post(path + "/exam", json={**EXAM, "cases": [case]}).json()
    assert not result["passed"] and not result["completed"] and result["score"] is None
    assert "contradict" in result["failures"][0]
    assert client.get(path).json()["status"] == "failed"


def test_quarantined_cognition_cannot_be_rebuilt_by_retrying_extraction(client, skill):
    source = skill["evidence_refs"][0]
    exp = client.get("/v1/cognitions/" + source).json()["evidence_refs"][0]
    client.patch(
        f"/v1/cognitions/{source}/status", json={"status": "quarantined"}
    ).raise_for_status()
    client.post(f"/v1/experiences/{exp}/extract").raise_for_status()
    ids = client.get("/v1/experiences/" + exp).json()["cognition_ids"]
    assert ids and source not in ids
    rebuilt = client.post("/v1/skills/build", json={**SCOPE, "name": "Copy", "cognition_ids": ids})
    assert rebuilt.status_code == 409


def test_disconnected_legacy_source_fails_closed_before_publication(client, skill):
    from server.config import get_settings
    from server.storage.sqlite import connect

    path = "/v1/skills/" + skill["id"]
    ref = skill["evidence_refs"][0]
    with connect(get_settings().database_url, write=True) as db:
        db.execute("UPDATE cognitions SET evidence_refs = ? WHERE id = ?", ('["not-origin"]', ref))
    assert client.post(path + "/exam", json=EXAM).status_code == 409
    assert client.get(path).json()["status"] == "candidate"
    rebuilt = client.post(
        "/v1/skills/build", json={**SCOPE, "name": "Copy", "cognition_ids": [ref]}
    )
    assert rebuilt.status_code == 409
    assert "not-origin" not in client.get("/v1/audit/cognition/" + ref).text
