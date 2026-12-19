"""Offline scheduling against the existing proposal threshold, without seeing the judgements."""

from collections import Counter, defaultdict
from itertools import combinations

from benchmark.protocol import check, hash_value
from scripts.value import probes
from scripts.value.decisions import Row
from scripts.value.procedures import FIELDS

METHODS = ("panel", "threshold", "triples", "balanced", "random", "first")
Goal = tuple[str, ...]
Order = dict[str, list[list[str]]]


def observed(q: Row) -> set[Goal]:
    available = {f: s for f, s in q["signs"].items() if s != "eq"}
    records: set[Goal] = {(k, "count") for k in available} | set(available.items())
    for x, y in combinations(FIELDS, 2):
        if x in available and y in available:
            mode = "same" if available[x] == available[y] else "opposite"
        elif x in available or y in available:
            mode = "first" if x in available else "second"
        else:
            continue
        records.add((x, y, mode))
    return records


def _eligible(counts: Counter[Goal]) -> set[str]:
    return {f for f in FIELDS if counts[f, "count"] >= 3 and counts[f, "lt"] and counts[f, "gt"]}


def required(rows: list[Row], *, contrast: bool) -> Counter[Goal]:
    counts = Counter(x for q in rows for x in observed(q))
    allowed = _eligible(counts)
    return Counter({k: 3 if k[-1] == "count" else 1 for k in counts
                    if (contrast or len(k) == 2) and set(k[:-1]) <= allowed})


def satisfied(rows: list[Row], goals: Counter[Goal]) -> bool:
    return goals <= Counter(k for q in rows for k in observed(q))


def cover(rows: list[Row], ties: dict[str, str], *, contrast: bool) -> list[Row]:
    required_all = required(rows, contrast=contrast)
    unused = {q["id"]: observed(q) for q in rows}
    missing = required_all.copy()
    chosen = []
    while missing:
        selected = min(unused, key=lambda k: (-len(unused[k] & missing.keys()), ties[k]))
        check(bool(unused[selected] & missing.keys()), "Unavailable observation")
        missing -= Counter(unused.pop(selected))
        chosen.append(selected)
    tasks = {q["id"]: q for q in rows}
    out = [tasks[k] for k in chosen]
    for index in reversed(range(len(out))):
        pending = out[:index] + out[index + 1:]
        if satisfied(pending, required_all):
            out = pending
    return out


def minimum(rows: list[Row]) -> int:
    """Exact lower bound in this study only. Never search arbitrary production batches."""
    check(len(rows) <= 20, "Exhaustive check only for small groups")
    goals = required(rows, contrast=True)
    if not goals:
        return 0
    facts = [observed(q) & goals.keys() for q in rows]
    for size in range(3, len(rows) + 1):
        if any(goals <= Counter(x for entry in subset for x in entry)
               for subset in combinations(facts, size)):
            return size
    raise ValueError("Unattainable goals")


def groups(history: list[Row]) -> dict[str, list[Row]]:
    by_flow = defaultdict(list)
    for q in history:
        if probes.separation(q):
            by_flow[q["workflow"]].append(q)
    return dict(by_flow)


def _best_three(group: list[Row]) -> list[Row]:
    def score(triple: tuple[Row, ...]) -> int:
        return len(_eligible(Counter(x for q in triple for x in observed(q))))
    return list(max(combinations(group, 3), key=score))


def sequences(history: list[Row], seed: int) -> Order:
    random = probes.select(history, "random", seed)
    first = probes.select(history, "weighted", seed)
    ties = {k: hash_value(["comparison-checks-1", seed, k]) for k in random}
    by_flow = groups(history)
    policy: Order = {k: [] for k in METHODS}
    policy["random"] = [[k] for k in random]
    policy["first"] = [[k] for k in first]
    for key in sorted(by_flow, key=lambda k: (-len(by_flow[k]), hash_value([seed, k]))):
        group = sorted(by_flow[key], key=lambda q: ties[q["id"]])
        if len(group) < 3:
            continue
        for name, contrast in (("panel", True), ("threshold", False)):
            selected = cover(group, ties, contrast=contrast)
            if selected:
                policy[name].append([q["id"] for q in selected])
        policy["triples"].append([q["id"] for q in group[:3]])
        policy["balanced"].append([q["id"] for q in _best_three(group)])
    return policy


def pick(order: Order, mode: str, limit: int) -> list[str]:
    check(type(limit) is int and limit > 0 and mode in METHODS, "Invalid budget or method")
    tasks = []
    for block in order[mode]:
        if len(tasks) + len(block) <= limit:
            tasks.extend(block)
    if mode != "panel":
        used = set(tasks)
        fill = [key for (key,) in order["random"] if key not in used]
        tasks += fill[:limit - len(tasks)]
    check(len(tasks) == len(set(tasks)) <= limit, "Duplicate review")
    return tasks
