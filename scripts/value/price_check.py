"""Reprice shared schedules under the earlier, lower cap. Do not replace the original test."""

from collections import defaultdict
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import allocation_study, partition, probe_scores, spending
from scripts.value import probe_study as study
from scripts.value import spending_study as costs
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI


def pairs(budget: tuple[int, spending.Schedule]) -> int:
    total, decisions = budget
    counts = [len(roles) for roles in decisions]
    doubles, singles = counts.count(2), counts.count(1)
    check(max(counts, default=0) <= 2 and total == doubles * 7 + singles * 5,
          "Unsupported reservation")
    return doubles


def controls(plans: dict[str, costs.Rated]) -> dict[str, costs.Rated]:
    order, key, fixed = plans["matched"]
    price = fixed[0]
    weights = [spending.value(items, methods[key]) for items, methods in order]
    check(price % 5 == 0 and pairs(fixed) % 5 == 0
          and plans["isolated"][2][0] == price, "Inconsistent shared budget")
    own, _, _ = plans["isolated"]
    local = spending.frontier([spending.value(g, p["joint"]) for g, p in own])
    check(spending.best(local, price) == plans["isolated"][2], "Different local optimum")
    return {
        **{k: plans[k] for k in ("matched", "isolated", "joint", "own")},
        "bounded": (order, key, spending.best(spending.frontier(weights), price)),
        "ranked": (order, key, spending.greedy(weights, price)),
    }


def metrics(trials: list[Row]) -> Row:
    control = [r["isolated"] for r in trials]
    result = {}
    for key in trials[0]:
        items = [r[key] for r in trials]
        matched = list(zip(items, control, strict=True))
        result[key] = {
            "correct": fmean(t["correct"] for t in items),
            "wrong": sum(t["wrong"] for t in items),
            "paid": fmean(sum(t["paid"]) for t in items),
            "reserve": fmean(sum(t["reserve"]) for t in items),
            "pairs": fmean(t["pairs"] for t in items),
            "net": fmean(a["correct"] - b["correct"] for a, b in matched),
            "cost_delta": fmean(sum(a["paid"]) - sum(b["paid"]) for a, b in matched),
            "wins": sum(costs.improved(a, b, paid=True) for a, b in matched),
        }
    return result


def _evaluate(
    cases: list[Row], truth: dict[str, str], grades: Row, draw: int, archive: Row,
) -> Row:
    folds = costs._groups(cases, draw)
    proposals: Row = defaultdict(dict)
    spend, reserve, logs = defaultdict(list), defaultdict(list), defaultdict(list)
    both: dict[str, int] = defaultdict(int)
    for held in range(FOLDS):
        past = [study._strip(q) for q in cases if folds[q["id"]] != held]
        tasks = [study._strip(q) for q in cases if folds[q["id"]] == held]
        assignments = costs.assignments(past)
        cache = {}
        for n, plans in assignments.items():
            for method, (order, arm, budget) in controls(plans).items():
                k = f"{method}.{n}"
                if (arm, budget) not in cache:
                    cache[arm, budget] = spending.book(order, arm, budget, truth, grades)
                rules, charged, signature = cache[arm, budget]
                check(charged["total"] <= budget[0], "Over budget")
                proposals[k].update(allocation_study.serve(rules, tasks, arm))
                reserve[k].append(budget[0])
                spend[k].append(charged["total"])
                logs[k].append(signature)
                both[k] += pairs(budget)
    summary: Row = {str(n): {} for n in costs.BUDGETS}
    for k, choices in proposals.items():
        method, label = k.split(".")
        stats = probe_scores.direct(cases, choices, truth)
        stats.update(reserve=reserve[k], paid=spend[k])
        if method not in ("bounded", "ranked"):
            check(stats == archive["stats"][k], "Previous outcome or bill changed")
        trace = hash_value([logs[k], choices])
        summary[label][method] = {**stats, "pairs": both[k], "trace": trace}
    return summary


def replay(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    original = read("spending")["runs"]
    samples = [_evaluate(raw[WIKI], truth, grades[WIKI], i, original[i + 1])
               for i in range(-1, partition.DRAWS)]
    stats = {k: metrics([record[k] for record in samples[1:]]) for k in samples[0]}
    return {"original": samples[0], "trials": stats, "proof": hash_value(samples),
            "draws": len(samples) - 1, "bounded": stats["60"]["bounded"]["wins"] >= 16,
            "ranked": stats["60"]["ranked"]["wins"] >= 16}
