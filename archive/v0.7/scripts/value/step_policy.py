"""Ablate sharing a verified read and a judgment versus storing their exact combination."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from benchmark.protocol import check
from scripts.value.decisions import Row
from scripts.value.procedures import ROLES, WORKERS

Feature = tuple[str, ...]


def goal(row: Row) -> Feature:
    return (str(row["n"]), *row["goal"])


def _similarity(a: Row, b: Row) -> float:
    if a["n"] != b["n"]:
        return 0.
    left = {a["nav"], *a["goal"]}
    right = {b["nav"], *b["goal"]}
    return len(left & right) / len(left | right)


def _choice(paths: Iterable[str]) -> str | None:
    top = Counter(paths).most_common(2)
    return top[0][0] if top and (len(top) == 1 or top[0][1] > top[1][1]) else None


@dataclass
class Steps:
    examples: list[Row] = field(default_factory=list)
    nav: dict[str, list[str]] = field(default_factory=dict)
    goals: dict[Feature, list[str]] = field(default_factory=dict)
    whole: dict[Feature, list[str]] = field(default_factory=dict)

    def observe(self, row: Row) -> None:
        if not row.get("teaching"):
            return
        path = row["teaching"]
        via, terminal = path.split(".")
        self.examples.append(row)
        self.nav.setdefault(row["nav"], []).append(via)
        self.goals.setdefault(goal(row), []).append(terminal)
        self.whole.setdefault((row["nav"], *goal(row)), []).append(path)

    def combine(self, query: Row) -> str | None:
        via = _choice(self.nav.get(query["nav"], []))
        field_name = _choice(self.goals.get(goal(query), []))
        return f"{via}.{field_name}" if via and field_name else None

    def lookup(self, query: Row) -> str | None:
        return _choice(self.whole.get((query["nav"], *goal(query)), []))

    def nearest(self, query: Row) -> str | None:
        scores = [(_similarity(row, query), row["teaching"]) for row in self.examples]
        best = max((s for s, _ in scores), default=0)
        return _choice(code for s, code in scores if s and s == best)


def fit(rows: Iterable[Row]) -> Steps:
    book = Steps()
    for row in rows:
        book.observe(row)
    return book


def unseen(history: list[Row], query: Row, path: str) -> bool:
    return not any(row.get("teaching") == path or (
        row.get("teaching") and row["nav"] == query["nav"] and goal(row) == goal(query)
    ) for row in history)


def _rotate(rows: list[Row]) -> list[Row]:
    changed = []
    for arity in (1, 2):
        group = [r for r in rows if r.get("teaching") and r["n"] == arity]
        for i, row in enumerate(group):
            changed.append({**row, "teaching": group[i - 1]["teaching"]})
    return changed


def propose(history: list[Row], tasks: list[Row]) -> Row:
    identifiers = [r["id"] for r in history + tasks]
    check(len(set(identifiers)) == len(identifiers), "Repeated or overlapping tasks")
    check(all(not r.keys() - {"id", "role", "nav", "goal", "expert", "options", "n", "prompt"}
              for r in tasks), "Unexpected recipient information")
    book = fit(history)
    rotated = fit(_rotate(history))
    own = {k: fit(r for r in history if r.get("role") == k) for k in ROLES}
    workers = {w: fit(r for r in history if r["worker"] == w) for w in WORKERS}
    pickers = {
        "parts": book.combine, "whole": book.lookup, "nearest": book.nearest,
        "expert": lambda r: r["expert"], "own": lambda r: own[r["role"]].combine(r),
        "rotated": rotated.combine, **{w: b.combine for w, b in workers.items()},
    }
    return {name: [pick(row) if "nav" in row else None for row in tasks]
            for name, pick in pickers.items()}
