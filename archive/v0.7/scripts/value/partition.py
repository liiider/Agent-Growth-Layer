"""Stress how many cases can meet a fixed approval requirement without collaboration."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import allocate, allocation_study, probe_scores
from scripts.value import probe_study as study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

DRAWS = 20


def folds(cases: list[Row], draw: int) -> dict[str, int]:
    keys = {q["id"] for q in cases}
    check(len(keys) == len(cases) == 1000 and 0 <= draw < DRAWS, "Unexpected draw")
    ordered = sorted(keys, key=lambda k: hash_value(["review-repartition-1", draw, k]))
    return {key: i % FOLDS for i, key in enumerate(ordered)}


def possible(history: list[Row], tasks: list[Row], share: bool) -> set[str]:
    counts: Counter[tuple[str, str, str, str]] = Counter()
    for q in history:
        for field, relation in q.get("signs", {}).items():
            for role in (q["role"], "all"):
                counts[q["workflow"], role, field, relation] += 1
    eligible = set()
    for q in tasks:
        for field, relation in q.get("signs", {}).items():
            if relation not in ("lt", "gt"):
                continue
            key, role = q["workflow"], q["role"]
            both = ("lt", "gt")
            if any(not counts[key, role, field, sign] for sign in both):
                continue
            usable = [counts[key, "all" if share else role, field, sign] for sign in both]
            if sum(usable) >= 5 and min(usable) >= 2:
                eligible.add(q["id"])
    return eligible


def win(main: Row, comparison: Row) -> bool:
    return main["correct"] >= comparison["correct"] + 10 and main["wrong"] <= comparison["wrong"]


def _evaluate(
    plan: allocate.Schedule, arm: str, cap: int, truth: dict[str, str], grades: Row,
    tasks: list[Row],
) -> tuple[Row, int, str]:
    rules, paid, checks = allocate.assign(plan, arm, cap, 0, truth, grades.__getitem__)
    result = allocation_study.serve(rules, tasks, arm)
    return result, paid["total"], hash_value([checks, rules])


def _round(cases: list[Row], truth: dict[str, str], grades: Row, draw: int) -> Row:
    assignment = folds(cases, draw)
    choices: Row = defaultdict(dict)
    spending: Row = defaultdict(list)
    locks: Row = defaultdict(list)
    individual, shared = set(), set()
    for held in range(FOLDS):
        history = [study._strip(q) for q in cases if assignment[q["id"]] != held]
        tasks = [study._strip(q) for q in cases if assignment[q["id"]] == held]
        shared.update(possible(history, tasks, True))
        individual.update(possible(history, tasks, False))
        all_roles = allocate.schedule(history, 0, separate=False)
        local = allocate.schedule(history, 0, separate=True)
        for cap in (*allocation_study.LIMITS, 0):
            for method in allocation_study.ARMS if cap else ("joint", "own"):
                label = method + ("." + str(cap) if cap else ".limited")
                plan = local if method == "own" else all_roles
                budget = cap or min(spending[k + ".60"][-1] for k in ("joint", "own"))
                result, count, proof = _evaluate(plan, method, budget, truth, grades, tasks)
                spending[label].append(count)
                locks[label].append(proof)
                choices[label].update(result)
    check(individual <= shared, "Role assignment impossible")
    summary = {}
    for label, output in choices.items():
        active = {k for k in output if output[k]}
        limit = individual if label.startswith("own.") else shared
        check(active <= limit, "Independent cases required")
        summary[label] = {
            **probe_scores.direct(cases, output, truth), "reviews": spending[label],
            "requires_sharing": sum(output[k] == truth[k] for k in active - individual),
        }
    return {"lock": hash_value([assignment, choices, locks]), "results": summary,
            "possible": {"own": len(individual), "joint": len(shared)}}


def run(read: probe_scores.Read) -> Row:
    raw, _, grades, truth = probe_scores.validate(read)
    data = [_round(raw[WIKI], truth, grades[WIKI], i) for i in range(DRAWS)]
    return {"source": hash_value(grades), "draws": data}


def replay(read: probe_scores.Read) -> Row:
    record = read("partitions")
    check(record == run(read), "Changed folds or assignment")
    results = [d["results"] for d in record["draws"]]
    counts = {}
    for label in ("30", "45", "60", "1000", "limited"):
        arms = ("own",) if label == "limited" else allocation_study.ARMS[1:]
        counts[label] = {
            a: sum(win(r["joint." + label], r[a + "." + label]) for r in results)
            for a in arms
        }
    return {"wins": counts, "sustained": min(counts[k]["own"] for k in ("60", "limited")) >= 16,
            "draws": len(results)}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Reassign", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    save(folder / "partitions.json", run(read))


if __name__ == "__main__":
    main()
