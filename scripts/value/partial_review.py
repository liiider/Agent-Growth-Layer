"""A missing output is not evidence for or against the use of a tool."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from benchmark.protocol import check
from scripts.value import outcome_review as review
from scripts.value.decisions import Row
from scripts.value.step_policy import Feature, goal

MODES = ("parts", "whole", "own", "count")
SCOPES = ("workflow", "path", "terminal")


@dataclass
class Support:
    mode: str = "parts"
    seen: set[str] = field(default_factory=set)
    passed: dict[Feature, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    blocked: dict[Feature, set[str]] = field(default_factory=lambda: defaultdict(set))

    def __post_init__(self):
        check(self.mode in MODES, "Unexpected eligibility rule")

    def _key(self, task: Row) -> Feature:
        return review._scope(task, "parts" if self.mode == "count" else self.mode)

    def add(self, task: Row) -> None:
        check(task["id"] not in self.seen and bool(task["verified"]), "Repeated review")
        self.seen.add(task["id"])
        key = self._key(task)
        for op, (_, value) in review.fields(task).items():
            if value == task["verified"]:
                self.passed[key][op] += 1
            else:
                self.blocked[key].add(op)

    def propose(self, task: Row) -> str | None:
        if not task.get("options"):
            return None
        key = self._key(task)
        counts = self.passed.get(key)
        if not counts:
            return None
        current = review.fields(task)
        if self.mode == "count":
            best = min(counts, key=lambda k: (-counts[k], k))
            return current[best][0] if best in current else None
        candidates = {k for k, n in counts.items() if n >= 2} - self.blocked.get(key, set())
        if not candidates or not candidates <= current.keys():
            return None
        if len({current[op][1] for op in candidates}) != 1:
            return None
        return current[min(candidates)][0]


def fit(history: list[Row], mode: str = "parts") -> Support:
    confidence = Support(mode)
    for row in history:
        confidence.add(row)
    return confidence


def manual(taught: list[Row], recipients: list[Row], scope: str) -> list[str | None]:
    check(scope in SCOPES, "Unknown stop scope")

    def key(task: Row) -> Feature:
        if scope == "workflow":
            return task["nav"], *goal(task)
        path = task["expert"]
        return (path,) if scope == "path" else (path.partition(".")[2],)

    stopped = {key(r) for r in taught if r["expert"] in r["options"]
               and r["options"][r["expert"]] != r["verified"]}
    return [row["expert"] if row.get("expert") and key(row) not in stopped else None
            for row in recipients]


def safe_change(before: Row, after: Row) -> bool:
    return (before["replaced"] > 0 and after["correct"] >= before["correct"]
            and after["f1"] >= before["f1"]
            and 2 * after["replaced_wrong"] <= before["replaced_wrong"]
            and 2 * after["loss"] <= before["loss"]
            and 5 * after["replaced"] >= 3 * before["replaced"])


def choices(taught: list[Row], recipients: list[Row]) -> Row:
    check(all("verified" not in r and "teaching" not in r for r in recipients),
          "Unexpected recipient label")
    check({r["id"] for r in taught}.isdisjoint(r["id"] for r in recipients), "Overlapping tasks")
    result = {}
    for mode in MODES:
        book = fit(taught, mode)
        result[mode] = [book.propose(r) for r in recipients]
    for scope in SCOPES:
        result[scope] = manual(taught, recipients, scope)
    return result
