"""Retain distinct supporting tasks and reject explanations with an observed contradiction."""

from collections import defaultdict
from dataclasses import dataclass, field

from benchmark.protocol import check
from scripts.value import outcome_review as review
from scripts.value.decisions import Row
from scripts.value.procedures import WORKERS
from scripts.value.step_policy import Feature, goal

MODES = ("parts", "own", "whole", "largest")


@dataclass
class Witnesses:
    mode: str = "parts"
    seen: set[str] = field(default_factory=set)
    evidence: dict[Feature, dict[str, set[str]]] = field(default_factory=dict)
    blocked: dict[Feature, set[str]] = field(default_factory=lambda: defaultdict(set))

    def __post_init__(self):
        check(self.mode in MODES, "Unexpected mode")

    def _key(self, row: Row) -> Feature:
        return review._scope(row, "parts" if self.mode == "largest" else self.mode)

    def add(self, row: Row) -> None:
        check(row["id"] not in self.seen and bool(row["verified"]), "Invalid feedback")
        key = self._key(row)
        self.seen.add(row["id"])
        supports = self.evidence.setdefault(key, {})
        for op, (_, digest) in review.fields(row).items():
            if digest == row["verified"]:
                supports.setdefault(op, set()).add(row["id"])
            else:
                self.blocked[key].add(op)

    def candidates(self, task: Row) -> set[str]:
        key = self._key(task)
        disallowed = self.blocked.get(key, set())
        eligible = {k: ids for k, ids in self.evidence.get(key, {}).items()
                    if k not in disallowed and len(ids) >= 2}
        if self.mode == "largest" and eligible:
            size = max(map(len, eligible.values()))
            return {k for k, ids in eligible.items() if len(ids) == size}
        return {k for k, ids in eligible.items()
                if not any(ids < group for group in eligible.values())}

    def propose(self, task: Row) -> str | None:
        if not task.get("options"):
            return None
        candidates = self.candidates(task)
        current = review.fields(task)
        if not candidates or not candidates <= current.keys():
            return None
        if len({current[k][1] for k in candidates}) > 1:
            return None
        return current[min(candidates)][0]


def fit(records: list[Row], mode: str = "parts") -> Witnesses:
    result = Witnesses(mode)
    for r in records:
        result.add(r)
    return result


def failed_checks(history: list[Row]) -> dict[str, list[str]]:
    """Leave the checked task out. Other independent goals cannot influence this fit."""
    grouped: dict[Feature, list[Row]] = defaultdict(list)
    for r in history:
        grouped[goal(r)].append(r)
    errors: dict[str, list[str]] = defaultdict(list)
    for subset in grouped.values():
        for i, row in enumerate(subset):
            path = fit(subset[:i] + subset[i+1:]).propose(row)
            if path and row["options"][path] != row["verified"]:
                errors[path.partition(".")[2]].append(row["id"])
    return {k: sorted(v) for k, v in errors.items()}


def all_choices(history: list[Row], tasks: list[Row]) -> Row:
    check(all(not r.keys() - {"id", "nav", "goal", "role", "expert", "prompt", "n", "options"}
              for r in tasks), "Unexpected recipient information")
    check({r["id"] for r in history}.isdisjoint(r["id"] for r in tasks), "Overlapping tasks")
    books = {k: fit(history, k) for k in MODES}
    books.update({w: fit([r for r in history if r["worker"] == w]) for w in WORKERS})
    results = {k: [book.propose(row) for row in tasks] for k, book in books.items()}
    blocked = failed_checks(history)
    results["replayed"] = [p if p and p.partition(".")[2] not in blocked else None
                           for p in results["parts"]]
    return results
