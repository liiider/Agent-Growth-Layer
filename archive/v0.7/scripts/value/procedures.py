"""Repeatable comparison advice using reviewed ordinal features only."""

from collections import Counter, defaultdict
from time import perf_counter_ns

from agent_growth.comparisons import ComparisonPlan, review_comparisons

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.team import elapsed

REVISION = hash_value("public-dates-comparisons-1")
FIELDS = ("start", "end", "span")
WORKERS = ("w1", "w2", "w3", "w4")
ROLES = ("direct", "linked")
SIDES = ("left", "right")


def _fit(rows: list[Row]) -> dict[str, ComparisonPlan]:
    inputs: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        if row.get("workflow"):
            key = row["workflow"]
            inputs[key].append({
                "workflow": key, "revision": REVISION, "run_id": row["id"],
                "signs": row["signs"], "winner": row["winner"],
            })
    return {k: review_comparisons(v) for k, v in inputs.items()}


def _choose(plans: dict[str, ComparisonPlan], item: Row) -> str | None:
    key = item.get("workflow")
    if not key or key not in plans:
        return None
    return plans[key].preview(workflow=key, revision=REVISION, signs=item["signs"])


def _rotate(history: list[Row]) -> list[Row]:
    grouped: dict[str, list[Row]] = defaultdict(list)
    for row in history:
        if row.get("workflow"):
            grouped[row["workflow"]].append(row)
    return [
        {**item, "winner": batch[(i + 1) % len(batch)]["winner"]}
        for batch in grouped.values() for i, item in enumerate(batch)
    ]


def _loose(history: list[Row], items: list[Row]) -> list[str | None]:
    # Count hits only. Use the first listed field and direction in a tie.
    hits: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
    directions = [(field, sign) for field in FIELDS for sign in ("lt", "gt")]

    def pick(row: Row, f: str, s: str) -> str | None:
        sign = row.get("signs", {}).get(f)
        if not sign or sign == "eq":
            return None
        return "left" if sign == s else "right"

    for row in history:
        if not row.get("workflow"):
            continue
        for op in directions:
            if pick(row, *op) == row["winner"]:
                hits[row["workflow"]][op] += 1
    selected = {key: max(directions, key=counts.__getitem__) for key, counts in hits.items()}
    return [pick(row, *selected[row["workflow"]]) if row.get("workflow") in selected else None
            for row in items]


def predict(
    history: list[Row], batches: dict[str, list[Row]],
) -> tuple[Row, Row, Row]:
    """Fit prior examples once. Recipient rows must not carry answers."""
    check(all("winner" not in row for entries in batches.values() for row in entries),
          "A recipient cannot supply its outcome")
    start = perf_counter_ns()
    pooled = _fit(history)
    timing: Row = {"fit_us": elapsed(start), "apply_us": {}}
    predictions: Row = {}
    for name, rows in batches.items():
        start = perf_counter_ns()
        predictions[name] = {"team": [_choose(pooled, item) for item in rows]}
        timing["apply_us"][name] = elapsed(start)
    workers = {w: _fit([r for r in history if r["worker"] == w]) for w in WORKERS}
    by_role = {k: _fit([r for r in history if r.get("role") == k]) for k in ROLES}
    moved = _fit(_rotate(history))
    separate = _fit([r for r in history if not r["overlap"]])
    for name, rows in batches.items():
        results = predictions[name]
        results["expert"] = [r.get("expert") for r in rows]
        results["loose"] = _loose(history, rows)
        results["rotated"] = [_choose(moved, r) for r in rows]
        results["own"] = [_choose(by_role[r["role"]], r) if r.get("role") else None for r in rows]
        results["other"] = [
            _choose(by_role[ROLES[1] if r["role"] == ROLES[0] else ROLES[0]], r)
            if r.get("role") else None for r in rows
        ]
        for w in WORKERS:
            results[w] = [_choose(workers[w], r) for r in rows]
        if name == "main":
            results["separate"] = [_choose(separate, r) for r in rows]
    plans = {name: v.model_dump(mode="json") for name, v in pooled.items()}
    return predictions, plans, timing
