"""Active review of historical results. Ask for answers only on selected tasks."""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.step_policy import Feature, goal

GROUPINGS = ("parts", "whole", "own")
METHODS = ("active", "frequency", "random")


def _scope(row: Row, mode: str) -> Feature:
    if mode == "parts":
        return goal(row)
    return (row["nav" if mode == "whole" else "role"], *goal(row))


def fields(row: Row) -> dict[str, tuple[str, str]]:
    """A related question cannot substitute the original subject for the missing relation."""
    groups: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for path, digest in row.get("options", {}).items():
        link, terminal = path.split(".")
        if (link == "self") == (row["role"] == "direct"):
            groups[terminal].append((path, digest))
    return {op: min(pairs) for op, pairs in groups.items() if len({v for _, v in pairs}) == 1}


@dataclass
class Book:
    mode: str = "parts"
    seen: set[str] = field(default_factory=set)
    supports: dict[Feature, list[str]] = field(default_factory=lambda: defaultdict(list))
    options: dict[Feature, set[str]] = field(default_factory=dict)

    def __post_init__(self):
        check(self.mode in GROUPINGS, "Unknown grouping")

    def add(self, task: Row, verified: str) -> None:
        check(task["id"] not in self.seen and bool(verified), "Repeated or empty review")
        group = _scope(task, self.mode)
        matches = {op for op, (_, value) in fields(task).items() if value == verified}
        self.options[group] = matches & self.options.get(group, matches)
        self.seen.add(task["id"])
        self.supports[group].append(task["id"])

    def propose(self, task: Row) -> str | None:
        if not task.get("options"):
            return None
        group = _scope(task, self.mode)
        candidates = self.options.get(group)
        if not candidates or len(self.supports[group]) < 2:
            return None
        current = fields(task)
        if not candidates <= current.keys():
            return None
        if len({current[c][1] for c in candidates}) != 1:
            return None
        return current[min(candidates)][0]


def _priority(
    book: Book, row: Row, size: int, available: dict[str, tuple[str, str]], mode: str,
) -> tuple[int, ...]:
    key = goal(row)
    seen = len(book.supports.get(key, []))
    candidates = book.options.get(key, set(available))
    values = {v for k, (_, v) in available.items() if k in candidates}
    if mode == "random":
        return 0, 0, 0, 0, 0
    if mode == "frequency":
        return -int(seen < 2), -size, 0, 0, 0
    unresolved = bool(candidates) and (seen < 2 or len(values) > 1)
    if not unresolved:
        return 0, 0, 0, 0, 0
    # A second demonstration should still contrast the original alternatives.
    diversity = len({v for _, v in available.values()})
    return -1, -size, -len(values), -diversity, -len(available)


def select(
    tasks: list[Row], ask: Callable[[str], str], limit: int, mode: str, seed: int,
) -> list[Row]:
    """Only the callback can expose outcomes. Unknown or duplicate inputs are errors."""
    check(mode in METHODS and type(limit) is int and limit > 0, "Invalid selection protocol")
    keys = {"id", "nav", "role", "goal", "n", "options", "worker"}
    check(len({r["id"] for r in tasks}) == len(tasks)
          and all(r.keys() <= keys for r in tasks), "Duplicate or labelled review input")
    available = {r["id"]: fields(r) for r in tasks}
    pool = [r for r in tasks if available[r["id"]]]
    sizes: dict[Feature, int] = defaultdict(int)
    for row in pool:
        sizes[goal(row)] += 1
    ties = {r["id"]: hash_value(["ask-outcomes-1", seed, r["id"]]) for r in pool}
    book = Book()
    picked = []
    for _ in range(min(limit, len(pool))):
        row = min(pool, key=lambda q: (
            _priority(book, q, sizes[goal(q)], available[q["id"]], mode), ties[q["id"]],
        ))
        answer = ask(row["id"])
        book.add(row, answer)
        pool.remove(row)
        picked.append(row)
    return picked
