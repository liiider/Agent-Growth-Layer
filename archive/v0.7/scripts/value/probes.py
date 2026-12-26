"""Choose historical checks without observing their labels or the recipient distribution."""

from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import combinations

from benchmark.protocol import check, hash_value
from scripts.value import procedures as ops
from scripts.value.decisions import Row

METHODS = ("weighted", "uniform", "random", "rounds", "rich", "distinct")
OPS = tuple((f, sign) for f in ops.FIELDS for sign in ("lt", "gt"))
OUTCOMES = (*ops.SIDES, "neither")
Difference = tuple[str, int, int]


def _check(rows: list[Row]) -> None:
    check(len({q["id"] for q in rows}) == len(rows), "Repeated case")
    for q in rows:
        if q.keys() == {"id"}:
            continue
        check(q.keys() == {"id", "role", "workflow", "signs"} and q["role"] in ops.ROLES
              and q["workflow"] and q["signs"].keys() <= set(ops.FIELDS)
              and set(q["signs"].values()) <= {"eq", "lt", "gt"},
              "Expected unlabelled relative comparisons")


def decisions(row: Row) -> list[str | None]:
    facts = row.get("signs", {})
    return [None if facts.get(f) in ("eq", None) else
            ("left" if facts[f] == s else "right") for f, s in OPS] + [None]


def separation(q: Row, truth: str | None = None) -> set[Difference]:
    """For grade separation, deferral is not an exact answer on either side."""
    check(truth in (None, *OUTCOMES), "Invalid result")
    options = decisions(q)
    pairs = combinations(range(len(options)), 2)
    return {(q["workflow"], i, j) for i, j in pairs
            if options[i] != options[j] and (truth is None or truth in (options[i], options[j]))}


def _sweep(patterns: dict[str, set[Difference]], mode: str, ties: dict[str, str]) -> list[str]:
    counts = Counter(pair for group in patterns.values() for pair in group)
    remaining = set(counts)
    checks = []
    while remaining:
        def priority(k: str) -> tuple[int, str]:
            changes = patterns[k] & remaining
            weight = len(changes) if mode == "uniform" else sum(counts[c] for c in changes)
            return -weight, ties[k]

        key = min(patterns, key=priority)
        check(bool(patterns[key] & remaining), "Selection stalled")
        remaining.difference_update(patterns[key])
        checks.append(key)
    return checks


def _rounds(rows: list[Row], mode: str, ties: dict[str, str]) -> list[str]:
    by_group: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        by_group[row["workflow"]].append(row)
    order = []
    for group in by_group.values():
        ranked = sorted(group, key=lambda q: ties[q["id"]])
        if mode == "rich":
            ranked.sort(key=lambda q: -sum(s != "eq" for s in q["signs"].values()))
        if mode == "distinct":
            seen: set[tuple[tuple[str, str], ...]] = set()
            deferred, fresh = [], []
            for row in ranked:
                pattern = tuple(sorted(row["signs"].items()))
                (deferred if pattern in seen else fresh).append(row)
                seen.add(pattern)
            ranked = fresh + deferred
        for i, row in enumerate(ranked):
            key = row["id"]
            order.append((i, -len(group), ties[key], key))
    return [k for *_, k in sorted(order)]


def select(rows: list[Row], mode: str, seed: int) -> list[str]:
    _check(rows)
    check(mode in METHODS and type(seed) is int and seed >= 0, "Invalid selection")
    diffs = {r["id"]: pairs for r in rows if (pairs := separation(r))}
    ties = {k: hash_value(["comparison-checks-1", seed, k]) for k in diffs}
    if mode == "random":
        return sorted(diffs, key=ties.__getitem__)
    if mode in ("weighted", "uniform"):
        return _sweep(diffs, mode, ties)
    return _rounds([r for r in rows if r["id"] in diffs], mode, ties)


def learn(rows: list[Row], ids: list[str], ask: Callable[[str], str]) -> list[Row]:
    _check(rows)
    tasks = {r["id"]: r for r in rows if separation(r)}
    check(len(set(ids)) == len(ids) and set(ids) <= tasks.keys(), "Check genuine past cases")
    reviews = [{**tasks[k], "winner": ask(k)} for k in ids]
    check(all(q["winner"] in OUTCOMES for q in reviews), "Missing judgement")
    return reviews


def suggest(reviews: list[Row], held: list[Row], *, by_role: bool = False) -> list[str | None]:
    """Unanimity of all rules that could have actually supplied every verified choice."""
    _check(held)
    ids = {r["id"] for r in reviews}
    check(len(reviews) == len(ids) and ids.isdisjoint(q["id"] for q in held), "Leaked history")

    def scope(q: Row) -> tuple[str, ...]:
        return (q["workflow"], q["role"]) if by_role else (q["workflow"],)

    supported: dict[tuple[str, ...], set[int]] = {}
    for review in reviews:
        answer = review["winner"]
        check(answer in OUTCOMES, "Unknown outcome")
        valid = {i for i, v in enumerate(decisions(review)) if v == answer}
        supported.setdefault(scope(review), valid.copy()).intersection_update(valid)
    picks = []
    for q in held:
        options = decisions(q)
        possible = {options[i] for i in supported.get(scope(q), ())} if "workflow" in q else set()
        picks.append(possible.pop() if len(possible) == 1 else None)
    return picks
