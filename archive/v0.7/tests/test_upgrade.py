import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from server.config import get_settings
from server.main import app
from server.storage.sqlite import connect, initialize_database, sqlite_path_from_url


def _legacy_database(path: Path) -> None:
    with sqlite3.connect(path) as db:
        db.execute(
            """CREATE TABLE skills (
               id TEXT PRIMARY KEY, agent_id TEXT, name TEXT, domain TEXT, intent TEXT,
               status TEXT, weight TEXT, confidence REAL, version TEXT, procedure TEXT,
               constraints TEXT, error_patterns TEXT, negative_examples TEXT, tool_policy TEXT,
               output_guidance TEXT, evidence_refs TEXT, exam_score REAL,
               created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        db.execute(
            """INSERT INTO skills (
               id, agent_id, name, domain, intent, status, weight, confidence, version, procedure,
               constraints, error_patterns, negative_examples, tool_policy, output_guidance,
               evidence_refs, exam_score)
               VALUES ('old', 'a', 'Old', 'd', 'i', 'verified', 'low', 0.9, '0.1.0',
                       '["legacy"]', '[]', '[]', '[]', '[]', '[]', '["prior"]', 1)"""
        )
        db.execute(
            """CREATE TABLE exams (
               id TEXT PRIMARY KEY, skill_id TEXT, evaluator TEXT, score REAL NOT NULL,
               passed INTEGER, failures TEXT, status_before TEXT, status_after TEXT,
               created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )"""
        )
        db.execute(
            """INSERT INTO exams VALUES ('legacy-exam','old','manual_score',1,1,
               '[]','testing','verified',CURRENT_TIMESTAMP)"""
        )
    db.close()


def test_upgrade_keeps_history_but_withholds_unsupported_verification():
    url = get_settings().database_url
    _legacy_database(sqlite_path_from_url(url))
    initialize_database(url)
    initialize_database(url)
    scope = {"agent_id": "a", "domain": "d", "intent": "i"}
    client = TestClient(app)
    skill = client.get("/v1/skills/old").json()
    assert skill["status"] == "candidate"
    assert skill["latest_exam"] is None and skill["exam_score"] is None
    assert skill["evidence_refs"] == ["prior"]
    assert client.get("/v1/skills/old/versions/0.1.0").json()["procedure"] == ["legacy"]
    report = client.get("/v1/audit/migrations", params=scope).json()
    assert len(report) == 1 and report[0]["skill_id"] == "old"
    assert report[0]["previous_status"] == "verified"
    assert report[0]["reason"] == "legacy_unbound_exam"
    audit = client.get("/v1/audit/skill/old").json()
    assert audit["sources"]["exams"][0]["exam_id"] == "legacy-exam"
    assert audit["sources"]["exams"][0]["skill_version"] is None
    assert client.post("/v1/guidance", json=scope).json()["guidance"]["verified_skills"] == []
    with connect(url) as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("SELECT COUNT(*) FROM exams").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM skill_versions").fetchone()[0] == 1


def test_newer_schema_is_refused_without_changes():
    url = get_settings().database_url
    with connect(url) as db:
        db.execute("PRAGMA user_version = 999")
    with pytest.raises(ValueError, match="newer"):
        initialize_database(url)
    with connect(url) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 999
        assert db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0


def test_migration_preview_only_upgrades_a_new_copy(tmp_path):
    from scripts.check_upgrade import preview
    from server.storage.migrations import SCHEMA_VERSION

    source = tmp_path / "old project.db"
    _legacy_database(source)
    original = source.read_bytes()
    target = tmp_path / "preview"
    result = preview(source, target)
    assert result["schema_before"] == 0 and result["schema_after"] == SCHEMA_VERSION
    assert result["counts"]["skills"] == 1 and result["counts"]["exams"] == 1
    assert result["review_items"] == 1 and result["references_unchanged"]
    assert source.read_bytes() == original
    assert "legacy-exam" not in (target / "report.json").read_text(encoding="utf-8")
    with pytest.raises(FileExistsError):
        preview(source, target)
    repeat = preview(target / "upgraded.db", tmp_path / "second")
    assert repeat["schema_before"] == SCHEMA_VERSION and repeat["review_items"] == 1


def test_migration_preview_rejects_missing_or_unrelated_database(tmp_path):
    from scripts.check_upgrade import preview

    source = tmp_path / "other.db"
    with pytest.raises(FileNotFoundError):
        preview(source, tmp_path / "missing")
    assert not source.exists()
    with sqlite3.connect(source) as db:
        db.execute("CREATE TABLE unrelated(id INTEGER)")
    db.close()
    with pytest.raises(ValueError, match="Agent Growth Layer"):
        preview(source, tmp_path / "unrelated")


def test_migration_failure_rolls_back_schema_and_status(monkeypatch):
    from server.storage import migrations

    url = get_settings().database_url
    _legacy_database(sqlite_path_from_url(url))

    def interrupt(db):
        db.execute("UPDATE skills SET status='failed'")
        raise RuntimeError("migration interrupted")

    monkeypatch.setattr(migrations, "_versioned_exams", interrupt)
    with pytest.raises(RuntimeError, match="interrupted"):
        initialize_database(url)
    with connect(url) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 0
        assert db.execute("SELECT status FROM skills").fetchone()[0] == "verified"
        assert (
            db.execute("SELECT 1 FROM sqlite_master WHERE name='event_receipts'").fetchone() is None
        )
