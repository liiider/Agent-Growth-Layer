"""Test independent plans and identical feasible reservations on new assignments."""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import allocate, allocation_study, partition, probe_scores, spending
from scripts.value import probe_study as study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

BUDGETS = (30, 45, 60)
Rated = tuple[allocate.Schedule, str, tuple[int, spending.Schedule]]


def assignments(history: list[Row]) -> dict[int, dict[str, Rated]]:
    together = allocate.schedule(history, 0, separate=False)
    individual = allocate.schedule(history, 0, separate=True)
    values = [spending.value(g, p["joint"]) for g, p in together]
    shared = spending.frontier(values)
    own = spending.frontier([spending.value(g, p["joint"]) for g, p in individual])
    easy = spending.frontier([spending.value(g, p["distinguish"]) for g, p in together])
    decisions = {}
    for bound in BUDGETS:
        price = spending.shared(shared, own, bound)
        decisions[bound] = {
            "joint": (together, "joint", spending.best(shared, bound)),
            "own": (individual, "own", spending.best(own, bound)),
            "greedy": (together, "joint", spending.greedy(values, bound)),
            "simple": (together, "distinguish", spending.best(easy, bound)),
            "matched": (together, "joint", (price, shared[price][1])),
            "isolated": (individual, "own", (price, own[price][1])),
        }
    return decisions


def _groups(cases: list[Row], draw: int) -> dict[str, int]:
    if draw < 0:
        return {r["id"]: r["fold"] for r in cases}
    keys = sorted((r["id"] for r in cases),
                  key=lambda k: hash_value(["review-spending-1", draw, k]))
    return {key: i % FOLDS for i, key in enumerate(keys)}


def _draw(cases: list[Row], truth: dict[str, str], grades: Row, draw: int) -> Row:
    groups = _groups(cases, draw)
    locks, spend, reserved, outcomes = defaultdict(list), defaultdict(list), defaultdict(list), {}
    for held in range(FOLDS):
        history = [study._strip(r) for r in cases if groups[r["id"]] != held]
        batch = [study._strip(r) for r in cases if groups[r["id"]] == held]
        check(len(batch) == 200, "Unbalanced fold")
        plans = assignments(history)
        cache = {}
        for bound, methods in plans.items():
            for label, (schedule, arm, allocation) in methods.items():
                key = f"{label}.{bound}"
                if (arm, allocation) not in cache:
                    cache[arm, allocation] = spending.book(schedule, arm, allocation, truth, grades)
                rules, costs, lock = cache[arm, allocation]
                locks[key].append(lock)
                spend[key].append(costs["total"])
                reserved[key].append(costs["reserve"])
                outcomes.setdefault(key, {}).update(allocation_study.serve(rules, batch, arm))
            for base, source in (("prior", "joint"), ("local", "own")):
                key = f"{base}.{bound}"
                rules, costs, lock = allocate.assign(
                    methods[source][0], source, bound, 0, truth, grades.__getitem__,
                )
                locks[key].append(lock)
                spend[key].append(costs["total"])
                reserved[key].append(bound)
                outcomes.setdefault(key, {}).update(allocation_study.serve(rules, batch, source))
    stats = {k: {**probe_scores.direct(cases, d, truth), "paid": spend[k], "reserve": reserved[k]}
             for k, d in outcomes.items()}
    return {"choices": hash_value([groups, locks, outcomes]), "stats": stats}


def improved(main: Row, comparison: Row, *, paid: bool) -> bool:
    return (partition.win(main, comparison)
            and (not paid or sum(main["paid"]) <= sum(comparison["paid"])))


def run(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    return {"source": hash_value(grades),
            "runs": [_draw(raw[WIKI], truth, grades[WIKI], i) for i in range(-1, partition.DRAWS)]}


def report(record: Row) -> Row:
    stats = [trial["stats"] for trial in record["runs"][1:]]
    check(len(stats) == partition.DRAWS, "Incomplete draws")
    counts = {}
    for n in BUDGETS:
        main = f"joint.{n}"
        shared, own = f"matched.{n}", f"isolated.{n}"
        check(all(g[shared]["reserve"] == g[own]["reserve"] for g in stats), "Unequal cap")
        tests = {k: sum(improved(g[main], g[f"{k}.{n}"], paid=False) for g in stats)
                 for k in ("simple", "greedy", "own", "local", "prior")}
        tests["fair"] = sum(improved(g[shared], g[own], paid=True) for g in stats)
        local = f"local.{n}"
        tests["preserve"] = sum(g[main]["correct"] >= g[local]["correct"]
                                and g[main]["wrong"] <= g[local]["wrong"] for g in stats)
        counts[str(n)] = tests
    return {"results": counts, "passed": counts["60"]["fair"] >= 16}


def replay(read: probe_scores.Read) -> Row:
    record = read("spending")
    check(record == run(read), "Changed prices or assignments")
    return report(record)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Spend", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    record = run(read)
    report(record)
    save(folder / "spending.json", record)


if __name__ == "__main__":
    main()
