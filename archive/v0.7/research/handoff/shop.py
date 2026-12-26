"""Read only the fictional retailer's handbook, tickets and settled receipts."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from . import kernel as k
from .kernel import Row

ROOT = Path(__file__).parent


@cache
def read(name: str) -> Any:
    if name not in {"handbook", "orders", "receipts", "expected", "table"}:
        raise ValueError("Unknown trial input.")
    return json.loads((ROOT / (name + ".json")).read_bytes())


def topics() -> dict[str, Row]:
    return read("handbook")


def current(topic: str, epoch: int) -> list[Row]:
    if epoch not in (1, 2):
        raise ValueError("Unrecognized revision.")
    rows = topics()[topic]["clauses"]
    versions = {r["source"].split("@")[0]: r for r in rows[:4 + epoch]}
    return list(versions.values())


def confirmations(board: list[Row]) -> list[Row]:
    allowed = {r["source"] for r in board if not r["paused"]}
    return [r for r in read("receipts") if r["source"] in allowed]


def orders() -> list[Row]:
    return read("orders")


def width(board: list[Row]) -> int:
    return len(topics()[board[0]["source"][0]]["fields"])


def manual(board: list[Row]) -> k.Table:
    return k.parse(board, read("table"), width=width(board))


def expected(q: Row, epoch: int) -> Row:
    return read("expected")[q["id"]][epoch - 1]


def exception(q: Row, epoch: int) -> bool:
    live = q["bits"].__getitem__
    rules = manual(current(q["topic"], epoch))[:-1]
    return sum(r.matches(live) for r in rules) > 1 or any(
        k.matches(r.when, live) and k.matches(r.unless, live) for r in rules
    )


def offer(q: Row, board: list[Row], evidence: list[Row], source: str) -> Row:
    selected = next(b for b in board if b["source"] == source)
    receipts = [r for r in evidence if r["source"] == source]
    action = selected["action"]
    desks = {r["desk"] for r in receipts}
    if selected["paused"] or len(desks) != 1 or len({r["operator"] for r in receipts}) < 2:
        return {"source": source, "action": "暂停", "desk": "", "tool": "hold"}
    tool = {"受理员": "open", "复核员": "sign"}[q["role"]]
    return {"source": source, "action": action, "desk": desks.pop(), "tool": tool}
