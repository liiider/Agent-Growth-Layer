"""Daily expected counts for the two fixed proposals in research/first-check.md."""

from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction
from typing import NamedTuple, TypedDict


class Cell(NamedTuple):
    keys: int  # capped at three
    same_day: bool
    gap: int  # capped at two


class Case(NamedTuple):
    day: date
    cell: Cell | None
    before: str
    after: str
    changed: bool
    labels: int
    a_rows: int
    a_bytes: int
    b_bytes: int

    @property
    def gain(self) -> int:
        return int(self.after == "hit") - int(self.before == "hit")


CONTROLS = ("never", "ties", "gap")
POLICIES = (*CONTROLS, "full", "item", "cell")
Weights = list[Fraction]
Scores = dict[str, dict[str, Fraction]]
Gate = dict[str, Fraction | str | int | bool | None]


class Report(TypedDict):
    daily: dict[str, int]
    policies: Scores
    gate: Gate


def _fill(weights: Weights, ranked: list[list[int]], budget: int) -> None:
    """All members of the last, possibly partial, priority band are exchangeable."""
    for positions in ranked:
        if not budget:
            break
        take = min(budget, len(positions))
        share = Fraction(take, len(positions))
        for i in positions:
            weights[i] = share
        budget -= take


def allocate(day: list[Case]) -> dict[str, Weights]:
    """Input contains only the eligible observations from one day."""
    budget = len(day) // 2
    plan = {name: [Fraction()] * len(day) for name in POLICIES}
    plan["full"] = [Fraction(1)] * len(day)
    bands: dict[tuple[int, int], list[int]] = defaultdict(list)
    cells: dict[Cell, list[int]] = defaultdict(list)
    for i, case in enumerate(day):
        if case.cell is None or case.day != day[0].day:
            raise ValueError("Expected one eligible batch")
        bands[case.cell.gap, -case.cell.keys].append(i)
        cells[case.cell].append(i)
    _fill(plan["ties"], [bands[b] for b in sorted(bands) if b[0] == 0], budget)
    _fill(plan["gap"], [bands[b] for b in sorted(bands)], budget)

    # Only these two oracles see today's labels.
    fixes = [i for i, case in enumerate(day) if case.gain > 0]
    if fixes:
        _fill(plan["item"], [fixes], budget)
    rates: dict[Fraction, list[int]] = defaultdict(list)
    for members in cells.values():
        rate = Fraction(sum(day[i].gain for i in members), len(members))
        if rate > 0:
            rates[rate].extend(members)
    _fill(plan["cell"], [rates[r] for r in sorted(rates, reverse=True)], budget)
    return plan


def _tally(cases: list[Case], weights: Weights) -> dict[str, Fraction]:
    fields = (
        "hit",
        "pass",
        "wrong",
        "unknown",
        "single",
        "changed",
        "fixed",
        "hurt",
        "checks",
        "a_rows",
        "a_bytes",
        "b_bytes",
    )
    m: dict[str, Fraction] = {k: Fraction() for k in fields}
    for row, weight in zip(cases, weights, strict=True):
        m[row.before] += 1 - weight
        m[row.after] += weight
        if row.labels == 1:
            m["single"] += (row.before == "hit") + weight * row.gain
        if weight:
            m["checks"] += weight
            m["changed"] += weight * row.changed
            m["fixed"] += weight * (row.gain > 0)
            m["hurt"] += weight * (row.gain < 0)
            m["a_rows"] += weight * row.a_rows
            m["a_bytes"] += weight * row.a_bytes
            m["b_bytes"] += weight * row.b_bytes
    return {
        "hits": m["hit"],
        "wrong": m["wrong"],
        "pass": m["pass"],
        "unverified": m["unknown"],
        "exact_set_hits": m["single"],
        "multi_hits": m["hit"] - m["single"],
        "checks": m["checks"],
        "checks_per_1000": 1000 * m["checks"] / len(cases),
        "changes": m["changed"],
        "rescued": m["fixed"],
        "regressed": m["hurt"],
        "candidate_rows_read": m["a_rows"],
        "a_reference_bytes": m["a_bytes"],
        "b_reference_bytes": m["b_bytes"],
        "reference_bytes": m["a_bytes"] + m["b_bytes"],
    }


def _gate(cases: list[Case], scores: Scores) -> Gate:
    def rank(name: str) -> tuple[Fraction, ...]:
        r = scores[name]
        return (-r["hits"], r["wrong"], r["reference_bytes"], r["checks"])

    control = min(CONTROLS, key=rank)
    base = scores[control]
    unknown = sum(c.changed and not c.labels for c in cases)
    misses = sum(c.labels > 0 for c in cases) - base["hits"]
    needed = max(Fraction(len(cases), 100), misses / 4)
    gate: Gate = {
        "control": control,
        "control_misses": misses,
        "unknown_changes": unknown,
        "minimum_additional_hits": needed,
        "one_percent": Fraction(len(cases), 100),
        "quarter_of_misses": misses / 4,
    }
    for oracle in ("item", "cell"):
        extra = scores[oracle]["hits"] - base["hits"]
        gate.update(
            {
                f"{oracle}_extra": extra,
                f"{oracle}_extra_per_1000": 1000 * extra / len(cases),
                f"{oracle}_miss_reduction_pct": 100 * extra / misses if misses else None,
                f"{oracle}_extra_wrong": scores[oracle]["wrong"] - base["wrong"],
                f"{oracle}_optimistic_extra": extra + unknown,
                f"{oracle}_ruled_out_even_with_unknowns": extra + unknown < needed,
            }
        )
    return gate


def evaluate(cases: list[Case]) -> Report:
    if not cases:
        raise ValueError("No statements")
    batches: dict[date, list[Case]] = defaultdict(list)
    ordered: list[Case] = []
    for case in cases:
        if case.cell is None:
            if case.changed or case.before != case.after:
                raise ValueError("Ineligible lookup changed a decision")
            ordered.append(case)
        else:
            batches[case.day].append(case)

    weights = {name: [Fraction()] * len(ordered) for name in POLICIES}
    daily: Counter[str] = Counter()
    for batch in batches.values():
        ordered.extend(batch)
        plan = allocate(batch)
        k = len(batch) // 2
        sizes = Counter(c.cell for c in batch)
        daily.update(
            {
                "eligible": len(batch),
                "eligible_days": 1,
                "budget": k,
                "zero_budget_days": int(k == 0),
                "nonempty_cells": len(sizes),
                "singletons": sum(n == 1 for n in sizes.values()),
                "item_gain": min(k, sum(c.gain > 0 for c in batch)),
            }
        )
        for name, shares in plan.items():
            if name != "full" and sum(shares) > k:
                raise ArithmeticError("Daily budget exceeded")
            weights[name].extend(shares)
    scores = {name: _tally(ordered, w) for name, w in weights.items()}
    top = scores["item"]["hits"]
    if top != scores["never"]["hits"] + daily["item_gain"]:
        raise ArithmeticError("Per-item ceiling disagrees with daily counts")
    if not top >= scores["cell"]["hits"] >= max(scores[n]["hits"] for n in CONTROLS):
        raise ArithmeticError("Ceilings out of order")
    return {
        "daily": {**{"budget": 0, "eligible": 0}, **daily},
        "policies": scores,
        "gate": _gate(cases, scores),
    }
