"""Public API contract shared by the wheel, the HTTP service and project clients."""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from agent_growth import ConflictError, GrowthEngine, NotFoundError
from fastapi.testclient import TestClient
from pydantic import ValidationError

from server.config import Settings
from server.main import create_app

SCOPE = dict(agent_id="local", domain="software_engineering", intent="code_change")
TASK = {**SCOPE, "task_id": "patch", "run_id": "one"}
FIX = "Run repository tests and report the command and exit code."


def record(engine, run="one", result="corrected", **extra):
    task = {**TASK, "run_id": run}
    guide = engine.guide(**task)
    values = dict(
        **task,
        guidance_id=guide.id,
        user_input="private-task",
        agent_output="private-output",
        result_status=result,
        feedback=FIX if result == "corrected" else None,
        **extra,
    )
    learned = engine.learn(**values)
    assert engine.learn(**values) == learned
    with pytest.raises(ConflictError):
        engine.learn(**{**values, "agent_output": "other"})
    return learned


def publish(engine):
    source = record(engine, injected_rules=[], execution_refs=["r1"])
    assert source["extraction_status"] == "succeeded"
    skill = engine.build_skill(
        **SCOPE, name="Test reporting", cognition_ids=source["cognition_ids"], event_id="build"
    )
    case = dict(
        input="change",
        actual_output="pytest exited 0",
        expected_behavior=["pytest", "exited 0"],
    )
    exam = engine.run_exam(
        skill["id"],
        skill_version=skill["version"],
        evaluator="manual_score",
        reviewer="fixture",
        rationale="The command and exit code are present.",
        score=1.0,
        cases=[case],
        require_human_review=True,
        event_id="grade",
    )
    assert exam["passed"] and exam["new_status"] == "needs_review"
    assert not engine.guide(**SCOPE).guidance["verified_skills"]
    review = engine.review(
        object_type="skill",
        object_id=skill["id"],
        decision="approve",
        reviewer="fixture",
        skill_version=skill["version"],
        exam_id=exam["exam_id"],
        event_id="review",
    )
    assert review["new_status"] == "verified"
    return skill


def test_embedded_is_offline_and_ignores_environment_and_cwd(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join([str(root), str(root / "sdk" / "python")]))
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("AGL_PROMPT_BUDGET=invalid\n", encoding="utf-8")
    monkeypatch.setenv("AGL_DATABASE_URL", "sqlite:///foreign.db")
    monkeypatch.setenv("AGL_LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("AGL_SEED_SKILLS_DIR", "/nonexistent")
    monkeypatch.setenv("AGL_PROMPT_BUDGET", "invalid")
    source = """
import sys, socket
def fail(*args, **kwargs):
    raise AssertionError("No network allowed")
socket.socket.connect = fail
from agent_growth import GrowthEngine
engine = GrowthEngine('offline.db')
g = engine.guide(agent_id='a', domain='software_engineering', intent='code_change')
assert g.id and 'Code Change Checklist' in g.to_prompt()
assert 'fastapi' not in sys.modules
"""
    subprocess.run([sys.executable, "-B", "-c", source], check=True)
    assert (tmp_path / "offline.db").exists() and not (tmp_path / "foreign.db").exists()


@pytest.mark.parametrize("strategy", ["recency", "bm25"])
def test_embedded_and_http_share_selection_and_evidence_after_restart(tmp_path, strategy):
    path = tmp_path / "local.db"
    skill = publish(GrowthEngine(path, retrieval_strategy=strategy))
    engine = GrowthEngine(path, retrieval_strategy=strategy)
    query = {**SCOPE, "context": {"message": "report tests"}}
    local = engine.guide(**query)
    assert local.rules[0]["id"] == skill["id"] and FIX in local.to_prompt()
    settings = Settings(
        database_url=f"sqlite:///{path}", retrieval_strategy=strategy, audit_token="local-test"
    )
    with TestClient(create_app(settings)) as client:
        remote = client.post("/v1/guidance", json=query).raise_for_status().json()
        assert remote["rules"] == local.rules
        assert remote["guidance"] == local.guidance
        headers = {"Authorization": "Bearer local-test"}
        for guidance_id in [remote["id"], local.id]:
            trace = client.get(f"/v1/audit/guidance/{guidance_id}", headers=headers).json()
            assert trace == engine.evidence("guidance", guidance_id, **SCOPE)
        data = dict(**SCOPE, groups={"baseline": ["one"], "retry": ["lost"]})
        assert client.post("/v1/evaluate", json=data).status_code == 401
        report = client.post("/v1/evaluate", json=data, headers=headers).raise_for_status().json()
        assert report == engine.evaluate(**data)

    with pytest.raises(NotFoundError):
        engine.evidence("skill", skill["id"], **{**SCOPE, "domain": "foreign"})
    engine.review(
        object_type="skill",
        object_id=skill["id"],
        decision="quarantine",
        reviewer="fixture",
        skill_version=skill["version"],
        event_id="hold",
    )
    assert not engine.guide(**query).guidance["verified_skills"]
    assert engine.evidence("guidance", local.id, **SCOPE)["sources"]["guidance"]


def test_reports_missing_runs_execution_confirmations_and_contradictory_feedback(tmp_path):
    engine = GrowthEngine(tmp_path / "report.db")
    record(engine, injected_rules=[], execution_refs=["r1"], metadata={"human_edited": True})
    complete = record(engine, "two", "success", metadata={"repeat_error": False})
    record(engine, "late", "timeout")
    record(engine, "other", "unspecified")
    engine.guide(**{**TASK, "run_id": "pending"})
    engine.guide(**{**TASK, "agent_id": "foreign", "run_id": "lost"})
    groups = {"before": ["one"], "after": ["two", "late", "other", "pending", "lost"]}
    report = engine.evaluate(**SCOPE, groups=groups)
    assert "private" not in json.dumps(report)
    before, after = report["groups"]["before"], report["groups"]["after"]
    assert before["samples"] == before["failed"] == before["human_edits"]["count"] == 1
    assert before["injection_unknown"] == before["injected"] == 0
    assert after["samples"] == 5 and after["scored"] == 2 and after["passed"] == 1
    assert after["pass_rate"] == 0.5 and after["timeouts"] == 1
    assert after["human_edits"]["rate"] is None
    assert after["repeat_errors"] == {"count": 0, "observed": 1, "rate": 0.0}
    assert after["injection_unknown"] == 3 and after["missing_execution"] == 3
    assert after["missing_runs"] == ["lost"] and after["missing_experiences"] == ["pending"]
    assert after["unknown_results"] == ["other"]
    assert after["failures"] == [{"run_id": "late", "reason": "timeout"}]
    feedback = dict(
        experience_id=complete["experience_id"],
        event_id="correct",
        feedback_type="human_corrected",
        content="private correction",
    )
    assert engine.feedback(**feedback) == engine.feedback(**feedback)
    revised = engine.evaluate(**SCOPE, groups=groups)["groups"]["after"]
    assert revised["passed"] == 0 and revised["human_edits"]["count"] == 1
    assert revised["failures"][0] == {"run_id": "two", "reason": "human_corrected"}
    with pytest.raises(ValidationError):
        engine.evaluate(**SCOPE, groups={"before": ["one", "one"]})
    with pytest.raises(ValidationError):
        engine.evaluate(**SCOPE, groups={"one": ["two"]}, executor="arbitrary")
    with pytest.raises(ValueError, match="event_id"):
        engine.learn(**SCOPE, user_input="question", agent_output="answer")


def test_sqlite_wait_limit_and_actionable_failure(tmp_path):
    path = tmp_path / "locked.db"
    engine = GrowthEngine(path, timeout=0.01)
    with pytest.raises(ValueError):
        GrowthEngine(path, timeout=float("nan"))
    db = sqlite3.connect(path)
    try:
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(TimeoutError, match="busy"):
            engine.guide(**TASK)
    finally:
        db.close()
    assert engine.guide(**TASK).id
