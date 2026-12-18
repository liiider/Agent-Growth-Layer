import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from server.storage import search_index
from server.storage.codec import decode_json as decode_json
from server.storage.codec import encode_json as encode_json
from server.storage.migrations import SCHEMA_VERSION, migrate

_busy_seconds = ContextVar("sqlite_wait_seconds", default=5.0)


@contextmanager
def busy_timeout(seconds: float) -> Iterator[None]:
    """Bound the wait for SQLite locks locally, including nested repository calls."""
    token = _busy_seconds.set(seconds)
    try:
        yield
    except sqlite3.OperationalError as exc:
        code = getattr(exc, "sqlite_errorcode", 0)
        if code & 255 in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
            raise TimeoutError("Database busy. Retry with the original request ID.") from exc
        raise
    finally:
        _busy_seconds.reset(token)


def initialize_database(database_url: str) -> None:
    if not database_url.startswith("sqlite:///"):
        msg = "Only sqlite:/// database URLs are supported in V0.1."
        raise ValueError(msg)

    database_path = Path(database_url.removeprefix("sqlite:///"))
    if database_path.parent != Path("."):
        database_path.parent.mkdir(parents=True, exist_ok=True)

    with connect(database_url) as connection:
        if connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
            return
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ValueError("Database schema is newer than this server.")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS guidance_requests (
              id TEXT PRIMARY KEY,
              agent_id TEXT NOT NULL,
              domain TEXT NOT NULL,
              intent TEXT NOT NULL,
              risk_level TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS experiences (
              id TEXT PRIMARY KEY,
              agent_id TEXT NOT NULL,
              domain TEXT NOT NULL,
              intent TEXT NOT NULL,
              user_input TEXT NOT NULL,
              agent_output TEXT NOT NULL,
              tools_used TEXT NOT NULL,
              retrieved_context TEXT NOT NULL,
              feedback TEXT,
              result_status TEXT NOT NULL,
              risk_level TEXT NOT NULL,
              extraction_status TEXT NOT NULL,
              metadata TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS cognitions (
              id TEXT PRIMARY KEY,
              experience_id TEXT NOT NULL,
              type TEXT NOT NULL,
              content TEXT NOT NULL,
              agent_id TEXT NOT NULL,
              domain TEXT NOT NULL,
              intent TEXT NOT NULL,
              confidence REAL NOT NULL,
              risk_level TEXT NOT NULL,
              weight TEXT NOT NULL,
              status TEXT NOT NULL,
              evidence_refs TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY(experience_id) REFERENCES experiences(id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS feedback (
              id TEXT PRIMARY KEY,
              experience_id TEXT NOT NULL,
              feedback_type TEXT NOT NULL,
              content TEXT NOT NULL,
              score REAL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY(experience_id) REFERENCES experiences(id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS imported_skills (
              id TEXT PRIMARY KEY,
              import_id TEXT NOT NULL,
              agent_id TEXT NOT NULL,
              name TEXT NOT NULL,
              domain TEXT NOT NULL,
              intent TEXT NOT NULL,
              status TEXT NOT NULL,
              weight TEXT NOT NULL,
              confidence REAL NOT NULL,
              procedure TEXT NOT NULL,
              constraints TEXT NOT NULL,
              evidence_refs TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS skills (
              id TEXT PRIMARY KEY,
              agent_id TEXT NOT NULL,
              name TEXT NOT NULL,
              domain TEXT NOT NULL,
              intent TEXT NOT NULL,
              status TEXT NOT NULL,
              weight TEXT NOT NULL,
              confidence REAL NOT NULL,
              version TEXT NOT NULL,
              procedure TEXT NOT NULL,
              constraints TEXT NOT NULL,
              error_patterns TEXT NOT NULL,
              negative_examples TEXT NOT NULL,
              tool_policy TEXT NOT NULL,
              output_guidance TEXT NOT NULL,
              evidence_refs TEXT NOT NULL,
              exam_score REAL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS exams (
              id TEXT PRIMARY KEY,
              skill_id TEXT NOT NULL,
              evaluator TEXT NOT NULL,
              score REAL NOT NULL,
              passed INTEGER NOT NULL,
              failures TEXT NOT NULL,
              status_before TEXT NOT NULL,
              status_after TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              FOREIGN KEY(skill_id) REFERENCES skills(id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS reviews (
              id TEXT PRIMARY KEY,
              object_type TEXT NOT NULL,
              object_id TEXT NOT NULL,
              decision TEXT NOT NULL,
              reviewer TEXT NOT NULL,
              notes TEXT NOT NULL,
              metadata TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        migrate(connection, version)


def sqlite_path_from_url(database_url: str) -> Path:
    if not database_url.startswith("sqlite:///"):
        msg = "Only sqlite:/// database URLs are supported."
        raise ValueError(msg)
    return Path(database_url.removeprefix("sqlite:///"))


@contextmanager
def connect(database_url: str, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    database_path = sqlite_path_from_url(database_url)
    if database_path.parent != Path("."):
        database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path, timeout=_busy_seconds.get())
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        if write:
            connection.execute("BEGIN IMMEDIATE")
        yield connection
        if write and connection.total_changes:
            search_index.synchronize(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def rebuild_index(database_url: str) -> dict[str, Any]:
    initialize_database(database_url)
    start = time.perf_counter()
    with connect(database_url, write=True) as db:
        result = search_index.rebuild(db)
    return {**result, "elapsed_ms": round((time.perf_counter() - start) * 1000, 3)}
