"""Preview the local SQLite upgrade on a new private copy. Never migrate the source."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import uuid4

from server.storage.events import digest
from server.storage.migrations import SCHEMA_VERSION
from server.storage.sqlite import initialize_database

ROOT = Path(__file__).resolve().parents[1]
TABLES = (
    "experiences",
    "cognitions",
    "skills",
    "exams",
    "reviews",
    "feedback",
    "guidance_requests",
    "imported_skills",
)


def _snapshot(db: sqlite3.Connection) -> tuple[dict[str, int], str]:
    existing = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    counts = {}
    references = []
    # SQL identifiers come solely from the fixed project table list.
    for table in TABLES:
        if table not in existing:
            continue
        counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if table in ("skills", "cognitions", "imported_skills"):
            refs = db.execute(f"SELECT id, evidence_refs FROM {table} ORDER BY id")
            references.extend((table, key, value) for key, value in refs)
    return counts, digest(references)


def preview(source: Path, directory: Path) -> dict[str, Any]:
    if not source.is_file():
        raise FileNotFoundError(source)
    uri = source.resolve().as_uri() + "?mode=ro"
    target = directory / "upgraded.db"
    with closing(sqlite3.connect(uri, uri=True)) as original:
        columns = {row[1] for row in original.execute("PRAGMA table_info(skills)")}
        if not {"id", "evidence_refs", "version", "status", "agent_id"} <= columns:
            raise ValueError("Expected an Agent Growth Layer skill database.")
        directory.mkdir(parents=True, exist_ok=False)
        with closing(sqlite3.connect(target)) as copy:
            original.backup(copy)
            before = copy.execute("PRAGMA user_version").fetchone()[0]
            counts, refs = _snapshot(copy)

    url = "sqlite:///" + target.resolve().as_posix()
    initialize_database(url)
    initialize_database(url)
    with closing(sqlite3.connect(target)) as db:
        after = db.execute("PRAGMA user_version").fetchone()[0]
        current, new_refs = _snapshot(db)
        if (
            after != SCHEMA_VERSION
            or refs != new_refs
            or any(current.get(table) != count for table, count in counts.items())
        ):
            raise RuntimeError("Schema, row counts or source references did not reconcile.")
        if (
            db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise RuntimeError("SQLite consistency check failed.")
        flagged = db.execute(
            "SELECT COUNT(*) FROM skill_transitions WHERE reason = 'legacy_unbound_exam'"
        ).fetchone()[0]
    report = {
        "schema_before": before,
        "schema_after": after,
        "counts": counts,
        "references_unchanged": True,
        "review_items": flagged,
        "integrity": "ok",
    }
    with (directory / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Path to an existing project SQLite database")
    args = parser.parse_args()
    folder = ROOT / "data" / "upgrade-check" / uuid4().hex
    try:
        result = preview(args.source, folder)
    except (OSError, ValueError, sqlite3.Error, RuntimeError) as error:
        parser.error(
            f"Upgrade preview failed ({type(error).__name__}). Check the source and schema."
        )
    print(json.dumps(result, indent=2))
    print("Private copy and report:", folder)


if __name__ == "__main__":
    main()
