"""A small, finite policy language for this trial. No generated code is executed."""

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from itertools import product
from typing import Any

Row = dict[str, Any]
Read = Callable[[int], str]


@dataclass(frozen=True)
class Rule:
    source: str
    when: tuple[str, ...]
    unless: tuple[str, ...]

    def matches(self, read: Read) -> bool:
        return matches(self.when, read) and not matches(self.unless, read)


Table = tuple[Rule, ...]


def matches(patterns: Sequence[str], read: Read) -> bool:
    return any(all(c == "-" or read(i) == c for i, c in enumerate(p)) for p in patterns)


def parse(board: list[Row], draft: Row, *, width: int) -> Table:
    """The owner fixes order, scope, actions and versions. A draft supplies masks only."""
    if not board or not isinstance(draft, dict) or not 1 <= width <= 6:
        raise ValueError("Invalid domain.")
    result = []
    for item in board:
        source = item["source"]
        row = draft.get(source)
        if (not isinstance(row, list) or len(row) != 2
                or not all(isinstance(v, list) and len(v) <= 8 for v in row) or not row[0]
                or any(not isinstance(p, str) or len(p) != width or set(p) - set("01-")
                       for group in row for p in group)):
            raise ValueError("Invalid or missing condition.")
        result.append(Rule(source, tuple(row[0]), tuple(row[1])))
    if result[-1].when != ("-" * width,) or result[-1].unless:
        raise ValueError("Missing default.")
    return tuple(result)


def ordered(table: Table, read: Read) -> str:
    local = cache(read)
    return next(row.source for row in table if row.matches(local))


def fit(board: list[Row], table: Table, verified: list[Row]) -> bool:
    """Recheck the proposed interpretation using only signed-off simulation history."""
    active = {r["source"] for r in board if not r["paused"]}
    if ({r["source"] for r in verified} != active
            or len({r["id"] for r in verified}) != len(verified)):
        return False
    for source in active:
        history = [r for r in verified if r["source"] == source]
        if (len({r["operator"] for r in history}) < 2
                or len({r["desk"] for r in history}) != 1
                or any(not r["desk"] or ordered(table, r["bits"].__getitem__) != source
                       for r in history)):
            return False
    return True


@dataclass(frozen=True)
class Ask:
    field: int
    no: "Ask | str"
    yes: "Ask | str"


def compile_plan(table: Table, history: list[str]) -> Ask | str:
    """Minimize total reads over past work plus one of every possible assignment."""
    width = len(table[0].when[0])
    worlds = ["".join(x) for x in product("01", repeat=width)]
    counts = Counter(history)
    if counts.keys() - set(worlds):
        raise ValueError("Invalid past state.")
    choices = {w: ordered(table, w.__getitem__) for w in worlds}

    @cache
    def solve(states: tuple[str, ...]) -> tuple[int, Ask | str]:
        first = choices[states[0]]
        if all(choices[s] == first for s in states):
            return 0, first
        weight = sum(counts[s] + 1 for s in states)
        options = []
        for i in range(width):
            zero = tuple(s for s in states if s[i] == "0")
            if not zero or len(zero) == len(states):
                continue
            left_cost, left = solve(zero)
            right_cost, right = solve(tuple(s for s in states if s[i] == "1"))
            options.append((weight + left_cost + right_cost, Ask(i, left, right)))
        return min(options, key=lambda v: v[0])

    return solve(tuple(worlds))[1]


def decide(plan: Ask | str, read: Read) -> str:
    while isinstance(plan, Ask):
        bit = read(plan.field)
        if bit not in ("0", "1"):
            raise ValueError("Missing live fact.")
        plan = plan.yes if bit == "1" else plan.no
    return plan
