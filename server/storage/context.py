"""Local context ledger. All state transitions share the caller's write lock."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from server.models.context import Member, RunInfo, Saved, Ticket, Version
from server.storage.sqlite import busy_timeout, connect

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS ctx_sources (
        workspace TEXT NOT NULL, source TEXT NOT NULL, revision TEXT NOT NULL,
        workflow TEXT NOT NULL, subject TEXT, owner TEXT, record TEXT NOT NULL,
        PRIMARY KEY(workspace, revision))""",
    """CREATE INDEX IF NOT EXISTS ctx_by_source ON ctx_sources(workspace, source)""",
    """CREATE TABLE IF NOT EXISTS ctx_heads (
        workspace TEXT NOT NULL, source TEXT NOT NULL, revision TEXT NOT NULL,
        PRIMARY KEY(workspace, source),
        FOREIGN KEY(workspace, revision) REFERENCES ctx_sources(workspace, revision))""",
    """CREATE TABLE IF NOT EXISTS ctx_runs (
        workspace TEXT NOT NULL, id TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL,
        workflow TEXT NOT NULL, subject TEXT NOT NULL, transfer TEXT, ready INTEGER NOT NULL,
        info TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(workspace, id))""",
    """CREATE UNIQUE INDEX IF NOT EXISTS ctx_once ON ctx_runs(workspace, transfer)
        WHERE ready=1 AND transfer IS NOT NULL""",
    """CREATE TABLE IF NOT EXISTS ctx_refs (
        workspace TEXT NOT NULL, id TEXT NOT NULL, revision TEXT NOT NULL,
        PRIMARY KEY(workspace, id, revision),
        FOREIGN KEY(workspace, id) REFERENCES ctx_runs(workspace, id),
        FOREIGN KEY(workspace, revision) REFERENCES ctx_sources(workspace, revision))""",
    """CREATE INDEX IF NOT EXISTS ctx_impact ON ctx_refs(workspace, revision)""",
    """CREATE TABLE IF NOT EXISTS ctx_transfers (
        workspace TEXT NOT NULL, transfer TEXT NOT NULL, recipient TEXT NOT NULL,
        role TEXT NOT NULL, record TEXT NOT NULL, PRIMARY KEY(workspace, transfer))""",
    """CREATE INDEX IF NOT EXISTS ctx_inbox ON ctx_transfers(workspace, recipient, role)""",
)


class Store:
    def __init__(self, database: Path, timeout: float, member: Member):
        self.url = f"sqlite:///{database}"
        self.timeout = timeout
        self.member = member
        self.space = member.workspace
        with self.transaction(write=True) as db:
            for statement in _SCHEMA:
                db.execute(statement)

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with busy_timeout(self.timeout), connect(self.url, write=write) as db:
            if not write:
                db.execute("BEGIN")
            yield db

    def current(
        self, db: sqlite3.Connection, workflow: str | None = None, subject: str | None = None,
    ) -> list[Version]:
        rows = db.execute(
            """SELECT s.record FROM ctx_heads h JOIN ctx_sources s
               ON s.workspace=h.workspace AND s.revision=h.revision
               WHERE h.workspace=? AND (s.owner IS NULL OR s.owner=?)
               AND (? IS NULL OR s.workflow=?) AND (? IS NULL OR s.subject IS NULL OR s.subject=?)
               ORDER BY h.source""",
            (self.space, self.member.actor, workflow, workflow, subject, subject),
        )
        return [
            version for row in rows
            if self.member.sees((version := Version.model_validate_json(row[0])).asset)
        ]

    def versions(self, db: sqlite3.Connection, key: str) -> Iterator[Version]:
        rows = db.execute(
            """SELECT record FROM ctx_sources WHERE workspace=? AND source=?
               ORDER BY rowid DESC""", (self.space, key),
        )
        return (Version.model_validate_json(row[0]) for row in rows)

    def visible(self, db: sqlite3.Connection, revision: str) -> bool:
        row = db.execute(
            "SELECT record FROM ctx_sources WHERE workspace=? AND revision=?",
            (self.space, revision),
        ).fetchone()
        return bool(row and self.member.sees(Version.model_validate_json(row[0]).asset))

    def append(self, db: sqlite3.Connection, version: Version) -> None:
        item = version.asset
        db.execute(
            "INSERT INTO ctx_sources VALUES (?,?,?,?,?,?,?)",
            (self.space, item.key, version.revision, item.workflow, item.subject, item.owner,
             version.model_dump_json()),
        )
        db.execute(
            """INSERT INTO ctx_heads VALUES (?,?,?)
               ON CONFLICT(workspace,source) DO UPDATE SET revision=excluded.revision""",
            (self.space, item.key, version.revision),
        )

    def run(self, db: sqlite3.Connection, run_id: str) -> Saved | None:
        row = db.execute(
            "SELECT record FROM ctx_runs WHERE workspace=? AND id=?", (self.space, run_id),
        ).fetchone()
        return Saved.model_validate_json(row[0]) if row else None

    def operator(self, info: RunInfo) -> bool:
        return (self.member.actor, self.member.role) == (info.actor, info.role)

    def runs(
        self, db: sqlite3.Connection, revision: str | None = None, *, attest: bool = False,
    ) -> Iterator[RunInfo]:
        rows = db.execute(
            """SELECT info FROM ctx_runs r WHERE workspace=?
               AND (? OR (actor=? AND role=?))
               AND (? IS NULL OR EXISTS (SELECT 1 FROM ctx_refs f WHERE
                    f.workspace=r.workspace AND f.id=r.id AND f.revision=?))
               ORDER BY r.rowid DESC""",
            (self.space, self.member.manage or (attest and self.member.attest),
             self.member.actor, self.member.role, revision, revision),
        )
        for row in rows:
            info = RunInfo.model_validate_json(row[0])
            if self.member.allows(info.workflow, info.subject):
                yield info

    def save(self, db: sqlite3.Connection, data: Saved) -> None:
        info = data.info
        db.execute(
            "INSERT INTO ctx_runs VALUES (?,?,?,?,?,?,?,?,?,?)",
            (self.space, info.run_id, info.actor, info.role, info.workflow, info.subject,
             info.transfer_id, info.status == "ready", info.model_dump_json(),
             data.model_dump_json()),
        )
        db.executemany(
            "INSERT INTO ctx_refs VALUES (?,?,?)",
            ((self.space, info.run_id, ref) for ref in data.references.values()),
        )

    def ticket(self, db: sqlite3.Connection, transfer: str) -> Ticket | None:
        row = db.execute(
            "SELECT record FROM ctx_transfers WHERE workspace=? AND transfer=?",
            (self.space, transfer),
        ).fetchone()
        return Ticket.model_validate_json(row[0]) if row else None

    def delivered(self, db: sqlite3.Connection, transfer: str) -> str | None:
        row = db.execute(
            "SELECT id FROM ctx_runs WHERE workspace=? AND transfer=? AND ready=1",
            (self.space, transfer),
        ).fetchone()
        return row[0] if row else None

    def inbox(self, db: sqlite3.Connection) -> Iterator[Ticket]:
        rows = db.execute(
            """SELECT record FROM ctx_transfers t WHERE workspace=? AND recipient=? AND role=?
               AND NOT EXISTS (SELECT 1 FROM ctx_runs r WHERE r.workspace=t.workspace
                              AND r.transfer=t.transfer AND r.ready=1) ORDER BY t.rowid DESC""",
            (self.space, self.member.actor, self.member.role),
        )
        for row in rows:
            ticket = Ticket.model_validate_json(row[0])
            if self.member.allows(ticket.workflow, ticket.subject):
                yield ticket

    def send(self, db: sqlite3.Connection, ticket: Ticket) -> None:
        db.execute(
            "INSERT INTO ctx_transfers VALUES (?,?,?,?,?)",
            (self.space, ticket.transfer_id, ticket.recipient, ticket.role,
             ticket.model_dump_json()),
        )
