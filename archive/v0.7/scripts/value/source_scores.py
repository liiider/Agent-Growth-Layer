"""Paired turn-level retrieval with a second constraint on the bytes actually passed on."""

from collections import Counter
from statistics import fmean

from benchmark.protocol import check
from scripts.value.decisions import Row

ARMS = "BUSRLJPT"
LIMITS = (("1", 1, None), ("5", 5, None), ("10", 10, None), ("half", 10, 1600),
          ("full", 10, 3200))


def read(row: Row, arm: str, count: int, budget: int | None = None) -> tuple[int, int, int]:
    hits = used = spent = 0
    for i in row["orders"][arm][:count]:
        size = row["sizes"][str(i)]
        if budget is None or spent + size <= budget:
            hits += int(i in row["gold"])
            used += 1
            spent += size
    return hits, used, spent


def _validate(row: Row, arms: tuple[str, ...]) -> None:
    n, gold, orders, sizes = (row[k] for k in ("n", "gold", "orders", "sizes"))
    check(type(n) is int and n > 0 and type(row["fold"]) is int and 0 <= row["fold"] < 5
          and 0 <= row["user_marks"] <= len(gold) and sorted(set(gold)) == gold
          and bool(gold) and set(orders) == set(arms), "Incomplete task")
    check(all(len(a) == len(set(a)) == min(10, n) for a in orders.values()),
          "Repeated message")
    used = {i for a in orders.values() for i in a}
    check(all(type(i) is int and 0 <= i < n for i in used.union(gold))
          and {str(i) for i in used} == set(sizes)
          and all(type(v) is int and v > 0 for v in sizes.values()), "Invalid source references")


def _score(rows: list[Row], arm: str, count: int, budget: int | None) -> tuple[Row, list[bool]]:
    results = [read(r, arm, count, budget) for r in rows]
    hits, amounts, sizes = zip(*results, strict=True)
    fraction = [n / len(r["gold"]) for r, n in zip(rows, hits, strict=True)]
    successes = [v == 1 for v in fraction]
    return {
        "all": sum(successes), "recall": fmean(fraction), "picked": sum(amounts),
        "bytes": sum(sizes), "hits": sum(hits),
    }, successes


def _breakdowns(rows: list[Row], success: dict[str, list[bool]]) -> Row:
    result: Row = {}
    for i, r in enumerate(rows):
        marks = len(r["gold"])
        for label in (
            "fold_" + str(r["fold"]), r["category"], "multiple" if marks > 1 else "one",
            "user_only" if marks == r["user_marks"] else "assistant_involved",
            "different_count" if r["different"] else "same_count",
        ):
            state = result.setdefault(label, Counter())
            state["n"] += 1
            for arm in success:
                state[arm] += int(success[arm][i])
    return {k: dict(t) for k, t in result.items()}


def summarize(rows: list[Row], arms: tuple[str, ...] = tuple(ARMS)) -> Row:
    target = arms[-1]
    check({r["fold"] for r in rows} == set(range(5)), "Incomplete folds")
    for row in rows:
        _validate(row, arms)
    totals: Row = {}
    hit: dict[str, dict[str, list[bool]]] = {}
    for arm in arms:
        totals[arm], hit[arm] = {}, {}
        for key, count, budget in LIMITS:
            totals[arm][key], hit[arm][key] = _score(rows, arm, count, budget)

    def pair(key: str, other: str, baseline: str) -> Row:
        outcomes = zip(hit[other][baseline], hit[target][key], strict=True)
        changes = [int(y) - int(x) for x, y in outcomes]
        diffs = [sum(v for r, v in zip(rows, changes, strict=True) if r["fold"] == f)
                 for f in range(5)]
        after, before = totals[target][key], totals[other][baseline]
        steady = sum(d >= 0 for d in diffs) >= 4 and after["recall"] >= before["recall"]
        passed = (100 * sum(diffs) >= 15 * len(rows) if key == "5" else
                  sum(diffs) >= 0 and 2 * after["bytes"] <= before["bytes"])
        return {"gain": changes.count(1), "loss": changes.count(-1),
                "folds": diffs, "passed": steady and passed}

    pairs = {k: pair("5", k, "5") for k in arms[:-1]}
    budgets = {k: pair("half", k, "full") for k in arms[:-1]}
    return {
        "n": len(rows), "available": sum(r["n"] for r in rows),
        "marked": sum(len(r["gold"]) for r in rows),
        "users": sum(r["user_marks"] for r in rows),
        "arms": totals, "pairs": pairs, "budgets": budgets,
        "groups": _breakdowns(rows, {k: hit[k]["5"] for k in arms}),
        "advantage": all(v["passed"] for v in pairs.values()),
        "lean": all(v["passed"] for v in budgets.values()),
    }
