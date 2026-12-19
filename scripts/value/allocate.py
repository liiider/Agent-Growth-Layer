"""Select teaching and exam cases from the same authorized pool, without their outcomes."""

from collections import Counter
from itertools import combinations

from benchmark.protocol import check, hash_value
from scripts.value import onboarding as school
from scripts.value import probes, review_panel
from scripts.value import procedures as ops
from scripts.value.decisions import Row

CHOOSERS = ("joint", "random", "balanced", "distinguish", "reserve")
Schedule = list[tuple[list[Row], Row]]


def possible(triple: list[Row]) -> tuple[set[str], set[str]]:
    """Distinct fields that can explain opposite directions on all three teaching records."""
    eligible = set()
    patterns = {}
    for field in ops.FIELDS:
        signs = [q["signs"].get(field) for q in triple]
        if set(signs) == {"lt", "gt"}:
            eligible.add(field)
            patterns[field] = tuple(v == signs[0] for v in signs)
    counts = Counter(patterns.values())
    return eligible, {k for k, v in patterns.items() if counts[v] == 1}


def _counts(batch: list[Row]) -> Counter[tuple[str, str, str]]:
    return Counter((q["role"], f, s) for q in batch
                   for f, s in q["signs"].items() if s in ("lt", "gt"))


def _priority(
    triple: list[Row], counts: Counter[tuple[str, str, str]],
) -> tuple[bool, tuple[int, int, int], int]:
    eligible, unique = possible(triple)
    used = _counts(triple)
    weight, roles = 0, 0
    feasible = False
    for f in eligible:
        for role in ops.ROLES:
            both = [(role, f, sign) for sign in ("lt", "gt")]
            if all(counts[k] > used[k] for k in both):
                feasible = True
                if f in unique:
                    weight += sum(counts[k] for k in both)
                    roles += 1
    return feasible, (weight, roles, len(unique)), len(eligible)


def _reserve(group: list[Row]) -> set[str]:
    counts = _counts(group)
    roles = sorted(ops.ROLES, key=lambda r: -sum(q["role"] == r for q in group))
    field = max(ops.FIELDS, key=lambda f: sum(counts[r, f, s] for r in roles for s in ("lt", "gt")))
    withheld = set()
    for role in roles:
        both = {q["signs"].get(field) for q in group if q["role"] == role}
        if {"lt", "gt"} <= both and len(group) - len(withheld) >= 5:
            for sign in ("lt", "gt"):
                withheld.add(next(q["id"] for q in group
                                  if q["role"] == role and q["signs"].get(field) == sign))
    return withheld


def lessons(rows: list[Row], seed: int) -> Row:
    probes._check(rows)
    check(len({q.get("workflow") for q in rows}) <= 1 and len(rows) <= 25, "Unexpected scope")
    if len(rows) < 5:
        return {}
    group = sorted(rows, key=lambda q: hash_value(["joint", seed, q["id"]]))
    withheld = _reserve(group)
    counts = _counts(group)
    best: Row = {}
    selected = {}
    found = False
    for subset in combinations(group, 3):
        ids = [r["id"] for r in subset]
        feasible, score, n = _priority(list(subset), counts)
        found |= feasible
        criteria = {"joint": score, "random": (0,), "balanced": (n,),
                    "distinguish": (score[2],), "reserve": (int(withheld.isdisjoint(ids)), n)}
        for name, rank in criteria.items():
            if name not in best or rank > best[name]:
                best[name] = rank
                selected[name] = ids
    return selected if found else {}


def schedule(history: list[Row], seed: int, *, separate: bool) -> Schedule:
    probes._check(history)
    result = []
    for batch in review_panel.groups(history).values():
        for role in (ops.ROLES if separate else ("all",)):
            group = [r for r in batch if role == "all" or r["role"] == role]
            picks = lessons(group, seed)
            if picks:
                result.append((group, picks))
    return sorted(result, key=lambda item: (-len(item[0]), hash_value(
        ["workflow", seed, item[0][0]["workflow"], item[0][0]["role"] if separate else "all"],
    )))


def _exam(
    examples: list[Row], group: list[Row], allowance: int, seed: int,
) -> list[Row]:
    plan, = ops._fit(examples).values()
    if len(plan.operations) != 1:
        return []
    ids = {q["id"] for q in examples}
    extra = [q for q in group if q["id"] not in ids]
    items = school.pick([], extra, plan.operations[0].field, "fill", seed)
    sizes = Counter(q["role"] for q in group)
    return sorted(items, key=lambda q: -sizes[q["role"]])[:2 * (allowance // 2)]


def assign(
    plan: Schedule, method: str, limit: int, seed: int, truth: dict[str, str], ask: school.Ask,
) -> tuple[Row, Counter[str], str]:
    check(method in (*CHOOSERS, "own") and type(limit) is int and limit >= 0, "Invalid arm")
    separate = method == "own"
    log = []
    rules: Row = {r: {} for r in ops.ROLES} if separate else {}
    costs: Counter[str] = Counter()
    for group, entries in plan:
        if limit - costs["total"] < 5:
            break
        ids = entries["joint" if separate else method]
        lessons = [q for q in group if q["id"] in ids]
        proposals = probes.learn(lessons, ids, truth.__getitem__)
        exam = _exam(proposals, group, limit - costs["total"] - len(ids), seed)
        approved, cost = school.train(lessons, ids, exam, truth, ask, "all", seed)
        log.extend(ids)
        log.extend(q["id"] for q in exam)
        costs.update(cost)
        (rules[group[0]["role"]] if separate else rules).update(approved)
    check(costs["total"] == len(log) == len(set(log)) <= limit, "Exceeded budget or reused a task")
    return rules, costs, hash_value(log)
