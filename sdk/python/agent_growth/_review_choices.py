"""Schedule distinct historical cases using only ordinal comparisons and receiving roles."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations

from agent_growth.comparisons import _Case

from server.storage.events import digest

SEARCH_LIMIT = 32
Counts = Counter[tuple[str, str, str]]


@dataclass(frozen=True, slots=True)
class Offer:
    workflow: str
    ids: tuple[str, ...]
    demand: tuple[tuple[str, int], ...]


def _counts(rows: tuple[_Case, ...] | list[_Case]) -> Counts:
    return Counter((r.role, f, s) for r in rows for f, s in r.signs.items() if s != "eq")


def _unique(rows: tuple[_Case, ...]) -> list[str]:
    # A field and its reverse imply identical choices with opposite directions.
    patterns = {}
    for field in rows[0].signs:
        values = [r.signs.get(field) for r in rows]
        if set(values) == {"lt", "gt"}:
            patterns[field] = tuple(v == values[0] for v in values)
    counts = Counter(patterns.values())
    return [field for field, pattern in patterns.items() if counts[pattern] == 1]


def _rate(
    triple: tuple[_Case, ...], total: Counts, roles: set[str],
) -> tuple[tuple[int, int, int], dict[str, int]]:
    used = _counts(triple)
    fields = _unique(triple)
    demand = {}
    weight = pairs = 0
    for field in fields:
        for role in roles:
            a, b = (role, field, "lt"), (role, field, "gt")
            if total[a] <= used[a] or total[b] <= used[b]:
                continue
            n = total[a] + total[b]
            weight += n
            pairs += 1
            demand[role] = max(demand.get(role, 0), n)
    return (weight, pairs, len(fields)), demand


def _shortlist(group: list[_Case]) -> tuple[list[_Case], bool]:
    # Only interchangeable for choosing a triple. All tasks remain eligible for checks.
    candidates = []
    seen: Counter[tuple[str, tuple[tuple[str, str], ...]]] = Counter()
    for row in sorted(group, key=lambda q: digest(["joint", 0, q.run_id])):
        key = row.role, tuple(sorted(row.signs.items()))
        seen[key] += 1
        if seen[key] <= 3:
            if len(candidates) >= SEARCH_LIMIT:
                return candidates, True
            candidates.append(row)
    return candidates, False


def offers(rows: list[_Case]) -> tuple[list[Offer], tuple[str, ...]]:
    grouped: dict[str, list[_Case]] = defaultdict(list)
    for q in rows:
        grouped[q.workflow].append(q)
    available = []
    limited = []
    for key, tasks in grouped.items():
        if len({q.revision for q in tasks}) != 1:
            raise ValueError("Use a single revision per workflow.")
        if len({f for q in tasks for f in q.signs}) > 16:
            raise ValueError("Use at most 16 fields per workflow.")
        roles = {q.role for q in tasks}
        if len(roles) > 32:
            raise ValueError("A standard can serve up to 32 roles.")
        group = [r for r in tasks if any(s != "eq" for s in r.signs.values())]
        if len(group) < 5:
            continue
        picks, clipped = _shortlist(group)
        if clipped:
            limited.append(key)
        counts = _counts(group)
        best = (0, 0, 0)
        offer = None
        for triple in combinations(picks, 3):
            score, demand = _rate(triple, counts, roles)
            if demand and score > best:
                best = score
                order = tuple(sorted(demand.items(), key=lambda item: (-item[1], item[0])))
                offer = Offer(key, tuple(r.run_id for r in triple), order)
        if offer:
            available.append((-len(group), digest(["workflow", 0, key, "all"]), offer))
    return [item for _, _, item in sorted(available, key=lambda r: r[:2])], tuple(sorted(limited))


def _next(
    offers: list[Offer], seats: dict[int, int], remaining: int,
) -> tuple[int, int, int] | None:
    best = None
    selected = None
    for i, choice in enumerate(offers):
        already = seats.get(i, 0)
        gain = 0
        for added, (_, value) in enumerate(choice.demand[already:], 1):
            cost = 2 * added + (0 if already else 3)
            if cost > remaining:
                break
            gain += value
            rank = (gain / cost, gain)
            if best is None or rank > best:
                best = rank
                selected = i, added, cost
    return selected


def allocate(
    options: list[Offer], limit: int,
) -> tuple[int, tuple[tuple[Offer, tuple[str, ...]], ...]]:
    seats: dict[int, int] = {}
    remaining = limit
    while choice := _next(options, seats, remaining):
        i, added, cost = choice
        seats[i] = seats.get(i, 0) + added
        remaining -= cost
    selected = tuple(
        (option, tuple(sorted(role for role, _ in option.demand[:seats[i]])))
        for i, option in enumerate(options) if i in seats
    )
    return limit - remaining, selected
