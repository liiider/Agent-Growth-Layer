"""Choose a reusable operation from the request alone, before reading today's facts."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from benchmark.protocol import check, hash_value
from scripts.value import projection as p
from scripts.value.evidence import FOLDS
from scripts.value.positive import LABELS
from scripts.value.work_study import lookup

Terms = frozenset[str]
Signs = dict[str, str]


@dataclass(frozen=True)
class Example:
    terms: Terms
    signs: Signs
    winner: str


@dataclass(frozen=True)
class Tree:
    net: int = 0
    errors: int = 0
    splits: int = 0
    operation: p.Plan = p.Plan()
    term: str = ""
    branches: tuple[Tree, Tree] | None = None

    @property
    def quality(self) -> tuple[int, int, int]:
        return self.net, -self.errors, -self.splits

    def select(self, terms: Terms) -> p.Plan:
        if self.branches:
            return self.branches[self.term in terms].select(terms)
        return self.operation


def assign(terms: list[Terms]) -> list[int]:
    """Do not split a vocabulary, even for requests with words in a different order."""
    weights = Counter(terms)
    check(len(weights) >= FOLDS and all(weights), "Insufficient or empty signature")
    loads = [0] * FOLDS
    groups = {}
    for group in sorted(weights, key=lambda k: (-weights[k], hash_value(sorted(k)))):
        held = min(range(FOLDS), key=lambda i: loads[i])
        loads[held] += weights[group]
        groups[group] = held
    return [groups[group] for group in terms]


def closest(records: list[Example], terms: Terms) -> list[Example]:
    top, total = 0, 1
    found = []
    for example in records:
        matches = len(terms & example.terms)
        union = len(terms | example.terms)
        delta = matches * total - top * union
        if matches and delta >= 0:
            if delta > 0:
                found = []
                top, total = matches, union
            found.append(example)
    return found


def nearby(records: list[Example], terms: Terms, signs: Signs) -> str | None:
    old = [(x.signs, x.winner) for x in closest(records, terms)]
    return lookup(old, signs, "nearest")


def borrow(records: list[Example], terms: Terms) -> p.Plan:
    return p.plan([{"signs": x.signs, "winner": x.winner, "workflow": "tied"}
                   for x in closest(records, terms)], "tied")


def _options(symmetric: bool) -> list[p.Plan]:
    pairs: list[tuple[str | None, str | None]] = [("left", "right"), ("right", "left")]
    if not symmetric:
        # Prefer no prediction for an unobserved direction in the independent control.
        options = (None, "left", "right")
        pairs = [(a, b) for a in options for b in options if a or b]
    return [p.Plan(k, a, b) for k in p.FIELDS for a, b in pairs]


def _outcomes(op: p.Plan, records: list[Example]) -> tuple[int, int]:
    """Use integer masks so that scoring any subset needs only two intersections."""
    good = bad = 0
    for i, event in enumerate(records):
        choice = p.decide(op, event.signs)
        if choice == event.winner:
            good |= 1 << i
        elif choice:
            bad |= 1 << i
    return good, bad


def fit(records: list[Example], *, symmetric: bool = True, depth: int = 4) -> Tree:
    check(0 <= depth <= 4 and all(
        x.terms and x.winner in LABELS and set(x.signs) <= set(p.FIELDS)
        and set(x.signs.values()) <= {"lt", "gt", "eq"} for x in records
    ), "Malformed work record or depth")
    terms = sorted({word for x in records for word in x.terms})
    features = [(term, sum(1 << i for i, x in enumerate(records) if term in x.terms))
                for term in terms]
    actions = [(op, *_outcomes(op, records)) for op in _options(symmetric)]
    minimum = 2 if symmetric else 1
    cache: dict[tuple[int, int], Tree] = {}

    def search(rows: int, levels: int) -> Tree:
        if (rows, levels) in cache:
            return cache[rows, levels]
        best = Tree()
        for op, valid, invalid in actions:
            right = (rows & valid).bit_count()
            if right < minimum:
                continue
            wrong = (rows & invalid).bit_count()
            quality = (right - 4 * wrong, -wrong, 0)
            if quality > best.quality:
                best = Tree(quality[0], wrong, operation=op)
        if levels and best.net < rows.bit_count() - 1:
            seen: set[int] = set()
            for term, mask in features:
                yes = rows & mask
                no = rows ^ yes
                if not no or not yes or min(no, yes) in seen:
                    continue
                seen.add(min(no, yes))
                a, b = search(no, levels - 1), search(yes, levels - 1)
                net = a.net + b.net - 1
                errors, splits = a.errors + b.errors, 1 + a.splits + b.splits
                if (net, -errors, -splits) > best.quality:
                    best = Tree(net, errors, splits, term=term, branches=(a, b))
        cache[rows, levels] = best
        return best

    return search((1 << len(records)) - 1, depth)
