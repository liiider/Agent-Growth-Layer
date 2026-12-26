"""Prioritize one unseen source per task with only other workers' visible feedback."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from benchmark.protocol import check, hash_value
from scripts.value.candidates import Pool
from scripts.value.decisions import Row
from scripts.value.ranking import Entry, learn

FIXED = ("sixth", "link", "gap")
METHODS = (*FIXED, "full", "shown")
LIMIT = 50
History = dict[int, Entry]
Predictor = Callable[..., tuple[list[list[int]], Row]]


@dataclass(frozen=True)
class Offer:
    index: int
    doc: int
    priority: float


def reviewable(history: list[Entry], field: str) -> History:
    """Only the recorded confirmation is carried into the selection step."""
    observations = {}
    for index, row in enumerate(history):
        visible = row.gold.intersection(row.pool.order[field][:5])
        if visible:
            doc = min(visible, key=lambda key: hash_value(["one", index, key]))
            observations[index] = replace(row, gold=frozenset((doc,)))
    return observations


def queue(offers: list[Offer]) -> list[Offer]:
    check(len(offers) == len({r.index for r in offers}), "Only one review per task")
    return sorted(offers, key=lambda r: (-r.priority, hash_value(["check", r.index])))[:LIMIT]


def _unseen(pool: Pool, field: str) -> set[int]:
    return set(pool.ids).difference(pool.order[field][:5])


def _fixed(history: History, field: str) -> dict[str, list[Offer]]:
    choices: dict[str, list[Offer]] = {k: [] for k in FIXED}
    for idx, row in history.items():
        order = row.pool.order[field]
        if len(order) >= 6:
            choices["sixth"].append(Offer(idx, order[5], 0))
        unseen = _unseen(row.pool, field)
        if unseen:
            scores = {k: v[-2] for k, v in zip(row.pool.ids, row.pool.features, strict=True)}
            doc = min(unseen, key=lambda d: (-scores[d], d))
            floor = min(scores[i] for i in order[:5])
            choices["link"].append(Offer(idx, doc, scores[doc]))
            choices["gap"].append(Offer(idx, doc, scores[doc] - floor))
    return {arm: queue(offers) for arm, offers in choices.items()}


def _shown(row: Entry, field: str) -> Entry:
    pool = row.pool
    ids = tuple(pool.order[field][:5])
    features = dict(zip(pool.ids, pool.features, strict=True))
    displayed = Pool(ids, tuple(features[i] for i in ids), {field: list(ids)})
    return replace(row, pool=displayed)


def build(
    history: History, field: str, workers: tuple[int, ...], *, fit: Predictor = learn,
) -> dict[str, list[Offer]]:
    check(len(workers) == 3 and set(workers) == {r.fold for r in history.values()}
          and all(len(r.gold) == 1 and r.gold <= set(r.pool.order[field][:5])
                  for r in history.values()), "Require three workers and only visible labels")
    plans = _fixed(history, field)
    for arm in ("full", "shown"):
        offers = []
        for worker in workers:
            training = [r for r in history.values() if r.fold != worker]
            if arm == "shown":
                training = [_shown(r, field) for r in training]
            indices = [i for i, r in history.items() if r.fold == worker and _unseen(r.pool, field)]
            if not indices:
                continue
            targets = [history[i].pool for i in indices]
            prediction: list[dict[int, int]] = []
            fit(training, targets, scores_out=prediction)
            for idx, pool, scores in zip(indices, targets, prediction, strict=True):
                check(set(scores) == set(pool.ids), "Unauthorized or missing source")
                doc = min(_unseen(pool, field), key=lambda d: (-scores[d], d))
                offers.append(Offer(idx, doc, scores[doc]))
        plans[arm] = queue(offers)
    return plans


def evaluate(
    history: list[Entry], field: str, offers: list[Offer],
) -> tuple[dict[int, int], list[Row]]:
    """Only now simulate a worker judging the one proposed source."""
    check(offers == queue(offers), "Expected a unique, ranked and limited review queue")
    accepted = {}
    log = []
    for item in offers:
        idx, doc = item.index, item.doc
        check(0 <= idx < len(history) and doc in _unseen(history[idx].pool, field),
              "Invalid extra source")
        row = history[idx]
        order = row.pool.order[field]
        if doc in row.gold:
            accepted[idx] = doc
        log.append({"i": idx, "rank": order.index(doc) + 1 if doc in order else None,
                    "accepted": doc in row.gold, "priority": item.priority,
                    "choice": hash_value([idx, doc])})
    return accepted, log


def primary(arms: Row, reference: Row) -> bool:
    candidate = arms["shown"]
    return (candidate["accept_rate"] + 1e-12 >= max(arms[k]["accept_rate"] for k in FIXED) + 0.20
            and candidate["all5"] + 1e-12 >= reference["all5"] + 0.03
            and candidate["all5"] + 1e-12 >= max(arms[k]["all5"] for k in FIXED) + 0.01
            and candidate["recall5"] >= reference["recall5"])
