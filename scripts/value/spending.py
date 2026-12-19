"""Allocate a fixed number of enquiries before seeing any selected outcomes."""

from collections import Counter
from itertools import combinations

from benchmark.protocol import check, hash_value
from scripts.value import allocate, onboarding
from scripts.value.decisions import Row
from scripts.value.procedures import ROLES

Roles = tuple[str, ...]
Schedule = tuple[Roles, ...]
Weights = dict[str, int]
Frontier = dict[int, tuple[int, Schedule]]


def value(group: list[Row], chosen: list[str]) -> Weights:
    examples = [r for r in group if r["id"] in chosen]
    check(len(examples) == len(set(chosen)) == len(chosen) == 3, "Invalid triple")
    _, fields = allocate.possible(examples)
    counts = allocate._counts(group)
    used = allocate._counts(examples)
    weights = {}
    for role in ROLES:
        for field in fields:
            keys = [(role, field, s) for s in ("lt", "gt")]
            if all(counts[k] > used[k] for k in keys):
                weights[role] = max(weights.get(role, 0), sum(counts[k] for k in keys))
    return weights


def subsets(weights: Weights) -> list[Roles]:
    return [r for i in range(1, len(weights) + 1) for r in combinations(sorted(weights), i)]


def price(roles: Roles) -> int:
    return 3 + 2 * len(roles) if roles else 0


def frontier(groups: list[Weights]) -> Frontier:
    plans: Frontier = {0: (0, ())}
    for weights in groups:
        next_round: Frontier = {}
        for roles in [*subsets(weights), ()]:
            gain = sum(weights[k] for k in roles)
            for cost, (score, earlier) in plans.items():
                total = cost + price(roles)
                if total not in next_round or score + gain > next_round[total][0]:
                    next_round[total] = score + gain, earlier + (roles,)
        plans = next_round
    return plans


def best(plans: Frontier, limit: int) -> tuple[int, Schedule]:
    check(type(limit) is int and limit >= 0, "Unknown budget")
    n = max((i for i in plans if i <= limit), key=lambda i: (plans[i][0], -i))
    return n, plans[n][1]


def shared(one: Frontier, two: Frontier, limit: int) -> int:
    return max(i for i in one.keys() & two.keys() if i <= limit)


def greedy(groups: list[Weights], limit: int) -> tuple[int, Schedule]:
    current: list[Roles] = [()] * len(groups)
    total = 0
    while True:
        options = []
        for index, weights in enumerate(groups):
            before = current[index]
            for roles in subsets(weights):
                if not set(before) < set(roles):
                    continue
                cost = price(roles) - price(before)
                if cost + total <= limit:
                    gain = sum(weights[k] for k in roles if k not in before)
                    options.append((-gain / cost, -gain, index, roles, cost))
        if not options:
            return total, tuple(current)
        _, _, which, new, more = min(options)
        total += more
        current[which] = new


def book(
    schedule: allocate.Schedule, method: str, chosen: tuple[int, Schedule],
    truth: dict[str, str], grades: Row,
) -> tuple[Row, Counter[str], str]:
    budget, decisions = chosen
    separate = method == "own"
    rules: Row = {role: {} for role in ROLES} if separate else {}
    costs: Counter[str] = Counter()
    log: list[str] = []

    def grade(key: str) -> Row:
        log.append(key)
        return grades[key]

    for (rows, orders), allowed in zip(schedule, decisions, strict=True):
        if not allowed:
            continue
        teach = orders["joint" if separate else method]
        selected = [q for q in rows if q["id"] in teach or q["role"] in allowed]
        log.extend(teach)
        roster, bill = onboarding.train(selected, teach, [], truth, grade, "fill", 0)
        check(all(set(r["roles"]) <= set(allowed) for r in roster.values()), "Unexpected role")
        costs.update(bill)
        (rules[rows[0]["role"]] if separate else rules).update(roster)
    check(len(log) == len(set(log)) == costs["total"] <= budget
          and budget == sum(price(v) for v in decisions), "Overspending or duplicate cases")
    costs["reserve"] = budget
    return rules, costs, hash_value([chosen, log, rules])
