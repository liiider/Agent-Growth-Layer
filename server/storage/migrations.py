"""Forward-only upgrades run under the same write lock as schema creation."""

import sqlite3

import yaml

SCHEMA_VERSION = 3


def migrate(connection: sqlite3.Connection, version: int) -> None:
    if version < 1:
        _task_tracking(connection)
        connection.execute("PRAGMA user_version = 1")
    if version < 2:
        _versioned_exams(connection)
        connection.execute("PRAGMA user_version = 2")
    if version < 3:
        from server.storage.search_index import create_index

        connection.execute("ALTER TABLE guidance_requests ADD COLUMN diagnostics TEXT")
        connection.execute("CREATE INDEX skill_sources_by_skill ON skill_sources(skill_id)")
        connection.execute(
            "CREATE INDEX skills_scope ON skills(agent_id,domain,intent,status,created_at)"
        )
        connection.execute(
            "CREATE INDEX cognition_scope ON cognitions(agent_id,domain,intent,status,created_at)"
        )
        connection.execute(
            "CREATE INDEX import_scope ON imported_skills(agent_id,domain,intent,status,created_at)"
        )
        create_index(connection)
        connection.execute("PRAGMA user_version = 3")


def _task_tracking(db: sqlite3.Connection) -> None:
    db.execute("ALTER TABLE guidance_requests ADD COLUMN task_id TEXT")
    db.execute("ALTER TABLE guidance_requests ADD COLUMN run_id TEXT")
    db.execute("ALTER TABLE guidance_requests ADD COLUMN event_id TEXT")
    db.execute("ALTER TABLE guidance_requests ADD COLUMN policy_version TEXT")
    db.execute("ALTER TABLE experiences ADD COLUMN task_id TEXT")
    db.execute("ALTER TABLE experiences ADD COLUMN run_id TEXT")
    db.execute("ALTER TABLE experiences ADD COLUMN event_id TEXT")
    db.execute(
        "ALTER TABLE experiences ADD COLUMN guidance_id TEXT REFERENCES guidance_requests(id)"
    )
    db.execute("ALTER TABLE experiences ADD COLUMN injected_rules TEXT")
    db.execute("ALTER TABLE experiences ADD COLUMN execution_refs TEXT NOT NULL DEFAULT '[]'")
    db.execute("ALTER TABLE feedback ADD COLUMN event_id TEXT")
    db.execute("ALTER TABLE cognitions ADD COLUMN superseded_by TEXT")
    db.execute(
        """CREATE UNIQUE INDEX scoped_run ON guidance_requests(agent_id, domain, intent, run_id)
           WHERE run_id IS NOT NULL"""
    )
    db.execute(
        """CREATE UNIQUE INDEX one_result_per_guidance ON experiences(guidance_id)
           WHERE guidance_id IS NOT NULL"""
    )
    db.execute("CREATE INDEX experience_cognitions ON cognitions(experience_id)")
    db.execute("CREATE INDEX experience_feedback ON feedback(experience_id)")
    db.execute(
        """CREATE TABLE guidance_rules (
            guidance_id TEXT NOT NULL REFERENCES guidance_requests(id),
            position INTEGER NOT NULL,
            id TEXT NOT NULL,
            version TEXT NOT NULL,
            layer TEXT NOT NULL,
            reason TEXT NOT NULL,
            evidence_refs TEXT NOT NULL,
            exam_id TEXT,
            PRIMARY KEY (guidance_id, position)
        )"""
    )
    db.execute("CREATE INDEX returned_version ON guidance_rules(id, version)")
    db.execute(
        """CREATE TABLE event_receipts (
            agent_id TEXT NOT NULL,
            domain TEXT NOT NULL,
            intent TEXT NOT NULL,
            event_id TEXT NOT NULL,
            digest TEXT NOT NULL,
            result TEXT NOT NULL,
            PRIMARY KEY (agent_id, domain, intent, event_id)
        )"""
    )


def _versioned_exams(db: sqlite3.Connection) -> None:
    db.execute("ALTER TABLE skills ADD COLUMN review_required INTEGER NOT NULL DEFAULT 0")
    db.execute("ALTER TABLE exams ADD COLUMN skill_version TEXT")
    db.execute("ALTER TABLE exams ADD COLUMN completed INTEGER NOT NULL DEFAULT 0")
    db.execute("ALTER TABLE exams ADD COLUMN case_version TEXT")
    db.execute("ALTER TABLE exams ADD COLUMN reviewer TEXT")
    db.execute("ALTER TABLE exams ADD COLUMN rationale TEXT")
    db.execute("ALTER TABLE exams ADD COLUMN evidence_refs TEXT NOT NULL DEFAULT '[]'")
    db.execute("ALTER TABLE exams ADD COLUMN cases TEXT NOT NULL DEFAULT '[]'")
    db.execute("ALTER TABLE reviews ADD COLUMN skill_version TEXT")
    db.execute("ALTER TABLE reviews ADD COLUMN exam_id TEXT REFERENCES exams(id)")
    db.execute("ALTER TABLE reviews ADD COLUMN new_status TEXT")
    db.execute("CREATE INDEX version_exams ON exams(skill_id, skill_version)")
    db.execute("CREATE INDEX object_reviews ON reviews(object_type, object_id, skill_version)")
    db.execute(
        """CREATE TABLE skill_sources (
             cognition_id TEXT NOT NULL, skill_id TEXT NOT NULL REFERENCES skills(id),
             PRIMARY KEY (cognition_id, skill_id)
           )"""
    )
    for row in db.execute("SELECT id, evidence_refs FROM skills"):
        db.executemany(
            "INSERT OR IGNORE INTO skill_sources (cognition_id, skill_id) VALUES (?, ?)",
            [(ref, row["id"]) for ref in yaml.safe_load(row["evidence_refs"]) or []],
        )
    db.execute(
        """UPDATE cognitions SET status = 'needs_review'
           WHERE risk_level = 'high' AND status = 'candidate'"""
    )
    db.execute(
        """CREATE TABLE skill_versions (
             skill_id TEXT NOT NULL REFERENCES skills(id),
             version TEXT NOT NULL,
             name TEXT NOT NULL,
             procedure TEXT NOT NULL,
             constraints TEXT NOT NULL,
             output_guidance TEXT NOT NULL,
             evidence_refs TEXT NOT NULL,
             created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
             PRIMARY KEY (skill_id, version)
           )"""
    )
    db.execute(
        """CREATE TABLE skill_transitions (
             skill_id TEXT NOT NULL REFERENCES skills(id),
             version TEXT NOT NULL,
             previous_status TEXT,
             new_status TEXT NOT NULL,
             reason TEXT NOT NULL,
             source_id TEXT,
             created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
           )"""
    )
    db.execute(
        """INSERT INTO skill_versions (skill_id, version, name, procedure, constraints,
                                      output_guidance, evidence_refs, created_at)
           SELECT id, version, name, procedure, constraints, output_guidance, evidence_refs,
                  updated_at FROM skills"""
    )
    # Legacy exams had no evidence or binding. Keep the original rows and report each downgrade.
    db.execute(
        """INSERT INTO skill_transitions (skill_id, version, previous_status, new_status, reason)
           SELECT id, version, status, 'candidate', 'legacy_unbound_exam' FROM skills
           WHERE status IN ('verified', 'needs_review', 'testing')"""
    )
    db.execute(
        """UPDATE skills SET status = 'candidate', exam_score = NULL, review_required = 1,
           updated_at = CURRENT_TIMESTAMP WHERE status IN ('verified', 'needs_review', 'testing')"""
    )
