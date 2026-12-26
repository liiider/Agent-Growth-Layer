"""Stress an observed review gain at equal history size, effort and recipient workload."""

from dataclasses import replace

from benchmark.protocol import check, hash_value
from scripts.value.candidates import Pool
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.ranking import Entry, learn
from scripts.value.review_queue import (
    LIMIT,
    History,
    Offer,
    Predictor,
    _shown,
    _unseen,
    queue,
)

BUDGETS = (5, 10, 20, 30)
ERRORS = (5, 10, 20)
SALTS = range(5)
MATCHED = ("personal", "peers")
ARMS = (
    *MATCHED, "shown", "all", "all_add", "confirmed_add", "omit",
    *(f"budget{n}" for n in BUDGETS),
    *(f"noise{n}_{salt}" for n in ERRORS for salt in SALTS),
)
Partition = tuple[int, list[int], list[int], list[int]]


def split(history: History, groups: list[str], workers: tuple[int, ...]) -> list[Partition]:
    by_worker = {
        w: sorted((i for i, r in history.items() if r.fold == w),
                  key=lambda i: hash_value(["history", i])) for w in workers
    }
    check(len(by_worker) == 3 and set(workers) == {r.fold for r in history.values()},
          "Expected three histories")
    partitions = []
    for w, indices in by_worker.items():
        others = [v for k, v in by_worker.items() if k != w]
        categories = sorted({groups[i] for i in indices}, key=lambda g: hash_value(["half", g]))
        for half in range(2):
            test = set(categories[half::2])
            tasks = [i for i in indices if groups[i] in test]
            rest = [i for i in indices if groups[i] not in test]
            count = min(100, len(rest), 2 * min(map(len, others)))
            peers = others[0][:(count + 1) // 2] + others[1][:count // 2]
            check(count >= 2 and bool(tasks) and test.isdisjoint(groups[i] for i in peers),
                  "Overlapping or missing history")
            partitions.append((w, rest[:count], peers, tasks))
    return partitions


def matched(
    history: History, groups: list[str], workers: tuple[int, ...], field: str,
    *, fit: Predictor = learn,
) -> tuple[dict[str, list[Offer]], list[Row]]:
    methods: dict[str, list[Offer]] = {k: [] for k in MATCHED}
    audit = []
    for worker, own, peers, tasks in split(history, groups, workers):
        audit.append({"worker": worker, "training": len(own), "targets": len(tasks),
                      "split": hash_value([own, peers, tasks])})
        for arm, source in zip(MATCHED, (own, peers), strict=True):
            rows = [_shown(history[i], field) for i in source]
            targets = [history[i].pool for i in tasks]
            scores: list[dict[int, int]] = []
            fit(rows, targets, scores_out=scores)
            for i, pool, values in zip(tasks, targets, scores, strict=True):
                check(set(values) == set(pool.ids), "Unexpected scores")
                unseen = _unseen(pool, field)
                if unseen:
                    doc = min(unseen, key=lambda k: (-values[k], k))
                    methods[arm].append(Offer(i, doc, values[doc]))
    return {k: queue(v) for k, v in methods.items()}, audit


def switch(log: list[Row], count: int, salt: int) -> set[int]:
    check(0 <= count <= len(log), "Invalid number of errors")
    order = sorted(log, key=lambda r: hash_value(["error", salt, r["i"], r["choice"]]))
    return {r["i"] for r in order[:count]}


def schedule(logs: dict[str, list[Row]]) -> dict[str, set[int]]:
    def passed(log: list[Row]) -> set[int]:
        return {r["i"] for r in log if r["accepted"]}

    shown = logs["shown"]
    check(all(len({r["i"] for r in v}) == len(v) == LIMIT for v in logs.values()),
          "Expected fifty distinct decisions")
    success = passed(shown)
    every = {r["i"] for r in shown}
    return {
        **{k: passed(logs[k]) for k in MATCHED},
        "shown": success, "all": every, "all_add": every,
        "confirmed_add": success, "omit": success,
        **{f"budget{n}": passed(shown[:n]) for n in BUDGETS},
        **{f"noise{n}_{s}": success ^ switch(shown, n, s) for n in ERRORS for s in SALTS},
    }


def _without(pool: Pool, doc: int) -> Pool:
    remaining = tuple(f for i, f in zip(pool.ids, pool.features, strict=True) if i != doc)
    return Pool(tuple(i for i in pool.ids if i != doc), remaining,
                {k: [i for i in v if i != doc] for k, v in pool.order.items()})


def revise(history: History, offers: list[Offer], used: set[int], arm: str) -> list[Entry]:
    changes = {o.index: o.doc for o in offers}
    check(arm in ARMS and used <= changes.keys() <= history.keys(), "Unreviewed replacement")
    out = []
    for i, item in history.items():
        if i not in used:
            out.append(item)
            continue
        doc = changes[i]
        check(doc in item.pool.ids and doc not in item.gold, "Invalid change")
        if arm == "omit":
            out.append(replace(item, pool=_without(item.pool, doc)))
        elif arm.endswith("_add"):
            out.append(replace(item, gold=item.gold.union([doc])))
        else:
            out.append(replace(item, gold=frozenset([doc])))
    return out


def worth_sharing(personal: Row, peers: Row) -> bool:
    return (peers["accepted"] - personal["accepted"] >= LIMIT * FOLDS * 0.05
            and peers["all5"] + 1e-12 >= personal["all5"] + 0.02
            and peers["recall5"] >= personal["recall5"])
