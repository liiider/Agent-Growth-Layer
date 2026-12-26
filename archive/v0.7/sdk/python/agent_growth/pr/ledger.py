"""Keep scoped references. Reading, adopting and merging are distinct events."""

import json
from datetime import datetime
from pathlib import Path

from server.core.errors import ConflictError, NotFoundError
from server.storage.sqlite import connect

from .github import Pull, Row
from .policy import Profile


def references(pr: Pull, profile: Profile, items: list[Row]) -> Row:
    return {
        c.key: dict(head=pr.head, base=pr.base if c.target == "merge" else None,
                    merge=pr.merge if c.target == "merge" else None, blob=c.blob,
                    run=i.get("run"), attempt=i.get("attempt"), job_id=i.get("job_id"),
                    reason=i["reason"])
        for c, i in zip(profile.checks, items, strict=True)
    }


class Ledger:
    def __init__(self, database: Path, scope: str):
        self.url = f"sqlite:///{database}"
        self.scope = scope
        with connect(self.url, write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS pr_reads (
                scope TEXT, run TEXT, subject TEXT, observed TEXT, refs TEXT,
                PRIMARY KEY(scope,run))""")
            db.execute("""CREATE INDEX IF NOT EXISTS pr_subject
                          ON pr_reads(scope,subject,observed)""")
            db.execute("""CREATE TABLE IF NOT EXISTS pr_receipts (
                scope TEXT, subject TEXT, run INTEGER, attempt INTEGER, job INTEGER,
                completed TEXT, result TEXT, PRIMARY KEY(scope,subject,run,attempt,job))""")

    def owned(self, run_id: str) -> tuple[str, Row]:
        with connect(self.url) as db:
            old = db.execute("SELECT subject,refs FROM pr_reads WHERE scope=? AND run=?",
                             (self.scope, run_id)).fetchone()
            if not old:
                raise NotFoundError("Run unavailable.")
            return old["subject"], json.loads(old["refs"])

    def last(self, subject: str) -> Row:
        with connect(self.url) as db:
            old = db.execute(
                """SELECT refs FROM pr_reads WHERE scope=? AND subject=?
                   ORDER BY observed DESC, rowid DESC LIMIT 1""", (self.scope, subject),
            ).fetchone()
            return json.loads(old["refs"]) if old else {}

    def record(
        self, run_id: str, subject: str, observed: datetime, refs: Row, items: list[Row],
    ) -> None:
        with connect(self.url, write=True) as db:
            db.execute("INSERT INTO pr_reads VALUES (?,?,?,?,?)",
                       (self.scope, run_id, subject, observed.isoformat(), json.dumps(refs)))
            for item in items:
                if not item.get("completed_at"):
                    continue
                key = (self.scope, subject, item["run"], item["attempt"], item["job_id"])
                value = (item["completed_at"], item["reason"])
                prior = db.execute(
                    """SELECT completed,result FROM pr_receipts
                       WHERE scope=? AND subject=? AND run=? AND attempt=? AND job=?""", key,
                ).fetchone()
                if not prior:
                    db.execute("INSERT INTO pr_receipts VALUES (?,?,?,?,?,?,?)", key + value)
                elif tuple(prior) != value:
                    raise ConflictError("Conflicting terminal receipts. Verify the original job.")
