"""Measure whether an existing independent outcome can replace a fresh inquiry."""

from dataclasses import dataclass
from itertools import combinations

from agent_growth.comparisons import ComparisonPlan, review_comparisons

from benchmark.protocol import check, hash_value
from scripts.value import allocate, probes
from scripts.value.decisions import Row
from scripts.value.procedures import ROLES
from scripts.value.schedule_replay import VERSION

METHODS = ("cached", "gaps", "work")
Slots = dict[str, dict[str, list[tuple[str, ...]]]]


@dataclass(frozen=True)
class Offer:
    ids: tuple[str, ...]
    slots: Slots

    def cost(self, ready: set[str]) -> int:
        teaching = sum(k not in ready for k in self.ids)
        tests = max((sum(ready.isdisjoint(pool) for pairs in roles.values() for pool in pairs)
                     for roles in self.slots.values()), default=0)
        return teaching + tests


@dataclass(frozen=True)
class Plan:
    original: Offer
    alternatives: list[Offer]
    history: Row
    roles: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    lessons: tuple[str, ...]
    checks: tuple[str, ...]
    paid: tuple[str, ...]
    roles: tuple[str, ...]
    conflicts: tuple[str, ...]
    proposal: ComparisonPlan


def _offer(
    ids: tuple[str, ...], history: Row, ordered: list[Row], roles: tuple[str, ...],
) -> Offer:
    _, fields = allocate.possible([history[k] for k in ids])
    slots: Slots = {}
    for field in sorted(fields):
        slots[field] = {}
        for role in roles:
            pair = [tuple(q["id"] for q in ordered if q["role"] == role and q["id"] not in ids
                          and q["signs"].get(field) == sign) for sign in ("lt", "gt")]
            if all(pair):
                slots[field][role] = pair
    return Offer(ids, slots)


def prepare(pool: list[Row], original: tuple[str, ...], roles: tuple[str, ...]) -> Plan:
    probes._check(pool)
    history = {q["id"]: q for q in pool}
    check(len({q.get("workflow") for q in pool}) == 1 and len(set(original)) == len(original) == 3
          and set(original) <= history.keys() and set(roles) <= set(ROLES), "Invalid assignment")
    ordered = sorted(pool, key=lambda q: hash_value(["exam", 0, q["id"]]))
    base = _offer(original, history, ordered, roles)
    candidates = sorted((q["id"] for q in pool if probes.separation(q)),
                        key=lambda k: hash_value(["joint", 0, k]))
    check(len(candidates) <= 25, "Expected a small public workflow")
    variants = [base]
    for ids in combinations(candidates, 3):
        if set(ids) == set(original):
            continue
        offer = _offer(ids, history, ordered, roles)
        if (offer.slots.keys() == base.slots.keys()
                and all(v.keys() == base.slots[k].keys() for k, v in offer.slots.items())):
            variants.append(offer)
    return Plan(base, variants, history, roles)


def _select(
    offer: Offer, proposal: ComparisonPlan, preferred: set[str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if len(proposal.operations) != 1:
        return (), ()
    seats = offer.slots[proposal.operations[0].field]
    exams = tuple(next((k for k in pool if k in preferred), pool[0])
                  for pairs in seats.values() for pool in pairs)
    return tuple(seats), exams


def review(plan: Plan, method: str, known: set[str], truth: dict[str, str]) -> Result:
    check(method in METHODS and known <= plan.history.keys(), "Unexpected history")
    best = plan.original
    if method == "work":
        best = min(plan.alternatives, key=lambda offer: offer.cost(known))
    check(set(best.ids) <= truth.keys(), "Missing teaching result")
    examples = [
        {"run_id": k, "revision": VERSION, "workflow": plan.history[k]["workflow"],
         "signs": plan.history[k]["signs"], "winner": truth[k]} for k in best.ids
    ]
    proposal = review_comparisons(examples)
    roles, exams = _select(best, proposal, known if method != "cached" else set())
    opened = (*best.ids, *exams)
    check(len(set(opened)) == len(opened) and len(exams) == 2 * len(roles),
          "An execution was counted twice")
    disclosed = known.union(opened)
    check(disclosed <= truth.keys(), "Missing result")
    conflicts = []
    if len(proposal.operations) == 1:
        for k in sorted(disclosed):
            row = plan.history[k]
            outcome = proposal.preview(workflow=row["workflow"], revision=VERSION,
                                       signs=row["signs"])
            if outcome and outcome != truth[k]:
                conflicts.append(k)
    paid = tuple(k for k in opened if k not in known)
    return Result(best.ids, exams, paid, () if conflicts else roles, tuple(conflicts), proposal)
