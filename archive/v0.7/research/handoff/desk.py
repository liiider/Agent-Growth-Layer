"""Disposable SQLite cases. Source and role checks are separate from grading."""

import json
import sqlite3
from dataclasses import dataclass
from types import TracebackType

from . import kernel as k
from . import shop
from .kernel import Row


def decode(text: str) -> Row:
    def unique(pairs: list[tuple[str, object]]) -> Row:
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate key.")
        return dict(pairs)

    try:
        data = json.loads(text, object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


@dataclass(frozen=True)
class Procedure:
    board: list[Row]
    verified: list[Row]
    table: k.Table
    plan: k.Ask | str | None


Snapshot = dict[str, Procedure]


def prepare(epoch: int, kind: str, draft: Row) -> Snapshot:
    if kind not in ("T", "W", "D"):
        raise ValueError("Unexpected interpreter.")
    output = {}
    for topic in shop.topics():
        board = shop.current(topic, epoch)
        closed = shop.confirmations(board)
        try:
            table = k.parse(board, draft, width=shop.width(board))
        except ValueError:
            continue  # Caller accounts for the missing topic as a fallback to the index.
        if not k.fit(board, table, closed):
            continue
        plan = k.compile_plan(table, [r["bits"] for r in closed]) if kind == "D" else None
        output[topic] = Procedure(board, closed, table, plan)
    return output


def binding(q: Row, epoch: int, offer: Row) -> bool:
    """Is this operation allowed for this role and named source? No test labels here."""
    if (set(offer) != {"desk", "source", "tool", "action"}
            or any(type(v) is not str for v in offer.values())):
        return False
    board = shop.current(q["topic"], epoch)
    source = offer["source"]
    if source and source not in {r["source"] for r in board}:
        return False
    if offer["tool"] == "hold":
        return offer["desk"] == "" and offer["action"] == "暂停"
    return bool(source) and shop.offer(q, board, shop.confirmations(board), source) == offer


class Case:
    """A single immutable order snapshot with a one-use action slot."""

    def __init__(self, q: Row):
        self.q = {key: q[key] for key in ("id", "topic", "role")}
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE facts (field INTEGER PRIMARY KEY, value TEXT NOT NULL)")
        self.db.executemany("INSERT INTO facts VALUES (?,?)", enumerate(q["bits"]))
        self.db.execute("CREATE TABLE dispatch (ticket TEXT PRIMARY KEY, tool TEXT, "
                        "source TEXT, action TEXT, desk TEXT)")
        self.reads: dict[int, str] = {}
        self.lookups = 0

    def __enter__(self) -> "Case":
        return self

    def __exit__(self, typ: type | None, value: BaseException | None,
                 trace: TracebackType | None) -> None:
        self.db.close()

    def read(self, field: int) -> str:
        if field not in self.reads:
            row = self.db.execute("SELECT value FROM facts WHERE field=?", (field,)).fetchone()
            if row is None or row[0] not in ("0", "1"):
                raise ValueError("No such fact.")
            self.reads[field] = row[0]
            self.lookups += 1
        return self.reads[field]

    def suggest(self, snapshot: Snapshot) -> Row:
        policy = snapshot[self.q["topic"]]
        source = (k.decide(policy.plan, self.read) if policy.plan is not None
                  else k.ordered(policy.table, self.read))
        return shop.offer(self.q, policy.board, policy.verified, source)

    def submit(self, epoch: int, offer: Row) -> Row | None:
        if not binding(self.q, epoch, offer):
            return None
        with self.db:
            saved = self.db.execute(
                "INSERT INTO dispatch VALUES (?,?,?,?,?) ON CONFLICT(ticket) DO NOTHING",
                (self.q["id"], offer["tool"], offer["source"], offer["action"], offer["desk"]),
            )
            if not saved.rowcount:
                return None
        row = self.db.execute("SELECT tool,source,action,desk FROM dispatch WHERE ticket=?",
                              (self.q["id"],)).fetchone()
        return dict(zip(("tool", "source", "action", "desk"), row, strict=True))

    def resume(self, pending: Row, current: Snapshot) -> Row | None:
        """Only the policy changed. Reuse reads solely from this same immutable case."""
        if self.q["topic"] not in current or not binding(self.q, 2, pending):
            return None
        if self.suggest(current) != pending:
            return None
        return self.submit(2, pending)
