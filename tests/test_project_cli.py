"""Project isolation and trusted-maintainer flow without a web server."""

import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from agent_growth.cli import execute
from agent_growth.project import Project, ProjectError

from server import __version__

ROOT = Path(__file__).resolve().parents[1]
RULE = "Report the test command, exit code and failures."
GUIDE = ["guide", "--task-id", "patch", "--run-id", "a"]


@pytest.fixture()
def project(tmp_path, monkeypatch):
    root = tmp_path / "first"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv("AGL_DATABASE_URL", f"sqlite:///{tmp_path / 'outside.db'}")
    assert "agl init" in cli("status", error="project")["message"]
    assert cli("init")["scope"]["domain"] == "software_engineering"
    assert not (tmp_path / "outside.db").exists()
    return root


def cli(*args, body=None, error=None):
    data = json.dumps(body, ensure_ascii=False) if body is not None else ""
    code, payload = execute(list(args), data)
    if error:
        assert code != 0 and payload["error"] == error, payload
    else:
        assert code == 0, payload
    return payload


def test_retransmission_during_extraction_keeps_one_experience_and_reports_live_state(
    project, monkeypatch
):
    from server.core.extractor import CognitionExtractor

    event = dict(
        task_id="patch",
        run_id="a",
        guidance_id=cli(*GUIDE)["id"],
        event_id="record-once",
        user_input="Verify the patch",
        agent_output="Unverified",
        feedback=RULE,
        result_status="corrected",
    )
    original = CognitionExtractor._build_candidate
    attempts = []

    def retry_while_processing(extractor, experience):
        # Pause after the receipt is durable, before there is a candidate to return.
        attempts.append(experience.id)
        assert len(attempts) == 1
        assert cli("learn", body=event) == {
            "experience_id": experience.id,
            "extraction_status": "processing",
            "cognition_ids": [],
        }
        cli("learn", body={**event, "feedback": "changed"}, error="conflict")
        return original(extractor, experience)

    monkeypatch.setattr(CognitionExtractor, "_build_candidate", retry_while_processing)
    completed = cli("learn", body=event)
    assert completed["extraction_status"] == "succeeded"
    assert len(completed["cognition_ids"]) == 1
    assert cli("learn", body=event) == completed
    assert attempts == [completed["experience_id"]]
    assert len(cli("experiences")["experiences"]) == 1


def test_cli_publication_retries_and_revocation_survive_new_sessions(project):
    assert cli("doctor")["ok"]
    first = cli(*GUIDE)
    assert first == cli(*GUIDE)
    assert "Code Change Checklist" in first["prompt"]
    event = dict(
        task_id="patch",
        run_id="a",
        guidance_id=first["id"],
        injected_rules=[],
        user_input="private-input",
        agent_output="private-answer",
        feedback=RULE,
        result_status="corrected",
        execution_refs=["attempt-a"],
    )
    record = cli("learn", body=event)
    assert record == cli("learn", body=event)
    cli("learn", body={**event, "agent_output": "different"}, error="conflict")
    assert record["cognition_ids"]
    assert len(cli("experiences")["experiences"]) == 1
    assert "private-" not in json.dumps(cli("experiences", record["experience_id"]))
    cli(
        "feedback",
        body=dict(
            event_id="note",
            experience_id=record["experience_id"],
            feedback_type="human_corrected",
            content=RULE,
        ),
    )
    draft = cli(
        "build",
        body=dict(
            event_id="draft", name="Run project tests", cognition_ids=record["cognition_ids"]
        ),
    )
    key, version = draft["id"], draft["version"]
    grade = cli(
        "exam",
        key,
        body=dict(
            skill_version=version,
            evaluator="checks",
            event_id="exam",
            cases=[
                {
                    "input": "fix",
                    "actual_output": "pytest exit 1. Failure in test.",
                    "expected_behavior": ["pytest", "exit 1", "Failure"],
                }
            ],
        ),
    )
    assert grade["passed"] and grade["new_status"] == "needs_review"
    review = dict(
        event_id="publish",
        decision="approve",
        skill_version=version,
        reviewer="fixture",
        exam_id=grade["exam_id"],
    )
    cli("review", key, body={**review, "exam_id": "stale"}, error="conflict")
    assert cli("review", key, body=review)["new_status"] == "verified"
    assert cli("skills", "--query", "project", "--status", "verified")["skills"][0]["id"] == key
    assert not cli("skills", "--query", "%_")["skills"]
    assert cli("index", "rebuild")["ready"]
    second = cli("guide", "--task-id", "fix", "--run-id", "b")
    assert second["rules"][0]["id"] == key and RULE in second["prompt"]
    summary = cli("report")
    assert summary["summary"]["linked"] == 1
    assert summary["groups"]["recent"]["missing_experiences"] == ["b"]
    assert cli("report", body={"groups": {"source": ["a"]}})["groups"]["source"]["failed"] == 1
    assert "private-" not in json.dumps(summary)
    cli("quarantine", key, "--version", version, "--reviewer", "fixture", "--event-id", "hold")
    cli("guide", "--task-id", "fix", "--run-id", "b", error="conflict")
    third = cli("guide", "--task-id", "fix", "--run-id", "c")
    assert key not in [r["id"] for r in third["rules"]] and RULE not in third["prompt"]
    old = cli("evidence", "run", "b")
    assert old["sources"]["guidance"][0]["rules"][0]["id"] == key
    assert cli("evidence", "skill", key, "--version", version)["sources"]["reviews"]


def test_bad_arguments_and_private_config_are_not_echoed(project):
    for body in [
        {"database": "private-path"},
        {"root": "private-root"},
        {"agent_id": "private-user"},
        {"task_id": "private-input"},
    ]:
        failure = cli("learn", body=body, error="invalid_request")
        assert "private-" not in json.dumps(failure)
    assert execute(["learn"], "{not-json")[0] != 0
    assert execute(["guide", "--project", "private-path"], "")[0] != 0
    assert execute(["learn"], '{"event_id":"a","event_id":"b"}')[0] != 0
    assert execute(["learn"], " " * 1_048_577)[0] != 0
    cli("init", error="project")
    cfg = project / ".agl" / "project.json"
    assert "database" not in cfg.read_text(encoding="utf-8")
    cfg.write_text('{"root":"private-config"}', encoding="utf-8")
    error = cli("doctor", error="project")
    assert "private-config" not in str(error) and "project.json" in str(error)


def test_binding_prevents_switching_projects_and_swapped_databases(project, tmp_path, monkeypatch):
    original = Project.open()
    a = cli(*GUIDE)
    foreign = tmp_path / "other"
    foreign.mkdir()
    monkeypatch.chdir(foreign)
    b = cli("init")
    assert b["project_id"] != original.config.project_id
    assert cli(*GUIDE)["id"] != a["id"]
    cli("evidence", "guidance", a["id"], error="not_found")
    cli(
        "learn",
        body=dict(
            task_id="patch", run_id="a", guidance_id=a["id"], user_input="?", agent_output="!"
        ),
        error="conflict",
    )
    original.check()
    with sqlite3.connect(foreign / ".agl" / "growth.db") as replacement:
        with sqlite3.connect(project / ".agl" / "growth.db") as source:
            source.backup(replacement)
    replacement.close()
    source.close()
    cli("status", error="project")
    copied = tmp_path / "copied"
    shutil.copytree(project, copied)
    monkeypatch.chdir(copied)
    cli("doctor", error="project")


def test_cannot_read_or_create_linked_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    outside = tmp_path / "other"
    outside.mkdir()
    cli("init")
    database = tmp_path / ".agl" / "growth.db"
    try:
        os.link(database, outside / "linked.db")
    except PermissionError:
        # Restricted Windows workspaces can deny link creation even for a disposable DB.
        # Exercise the same metadata check there. The native test also runs outside that sandbox.
        lstat = Path.lstat

        def linked_stat(path):
            details = lstat(path)
            if path == database:
                return SimpleNamespace(st_mode=details.st_mode, st_nlink=2)
            return details

        monkeypatch.setattr(Path, "lstat", linked_stat)
    cli("doctor", error="project")
    with pytest.raises(ProjectError):
        Project.open()


def test_skill_is_installed_locally_and_existing_content_is_preserved(project):
    result = cli("skill", "install")
    destination = project / ".agents" / "skills" / "agent-growth" / "SKILL.md"
    assert result["installed"] and destination.is_file()
    assert destination.read_bytes() == (ROOT / "skills/agent-growth/SKILL.md").read_bytes()
    assert not cli("skill", "install")["installed"]
    destination.write_text("locally-maintained", encoding="utf-8")
    cli("skill", "install", error="project")
    assert destination.read_text(encoding="utf-8") == "locally-maintained"


def test_python_module_json_exit_status_and_no_import_side_effect(tmp_path):
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "sdk/python")])}

    def launch(command):
        return subprocess.run(
            [sys.executable, "-B", "-m", "agent_growth", command],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
            timeout=30,
        )

    info = launch("--version")
    assert info.returncode == 0 and json.loads(info.stdout)["version"] == __version__
    failure = launch("doctor")
    assert failure.returncode and json.loads(failure.stdout)["error"] == "project"
    assert not failure.stderr and not (tmp_path / ".agl").exists()
    success = launch("init")
    assert success.returncode == 0 and json.loads(success.stdout)["project_id"]
    assert json.loads(launch("doctor").stdout)["ok"]
