"""Bind all procedures to the exact questions and options before the follow-up scoring."""

import argparse
import json
from collections.abc import Callable
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import (
    outcome_scores,
    outcome_study,
    partial_scores,
    scope_study,
    step_inputs,
    step_scores,
    support_scores,
    support_sets,
)
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import TRIALS
from scripts.value.procedures import WORKERS
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh


def seal(runs: Row) -> Row:
    check(runs.keys() == step_inputs.SPLITS.keys(), "Missing prediction group")
    return {"protocol": "operation-decisions-1", "predictions": runs}


def pin(lock: Row, runs: Row) -> None:
    check(lock == seal(runs), "Predictions differ from the recorded choices")


def first_gates(trial: Row) -> Row:
    arms = trial["arms"]
    candidate = arms["parts"]
    n = candidate["n"]
    vs = {k: outcome_scores.wins(n, candidate, arms[k]) for k in ("whole", "nearest", "own")}
    best = max(arms[k]["correct"] for k in WORKERS)
    expert = arms["expert"]
    return {
        "model": candidate["signal"], "vs": vs,
        "decomposition": vs["nearest"] and vs["whole"] and candidate["unseen_exact"] >= 5,
        "personal": (100 * (candidate["correct"] - best) >= 2 * n
                     and candidate["f1"] >= max(arms[k]["f1"] for k in WORKERS)),
        "expert": (100 * (candidate["correct"] - expert["correct"]) >= 2 * n
                   and candidate["input_saved"] >= expert["input_saved"]),
    }


def _predictions(orders: Row, trials: Row, prior: Row, split: str) -> str:
    step_inputs.replay(trials, prior, split)
    outcome_study.verify(orders, trials)
    second = outcome_study.locks(orders, trials)
    third = {}
    fourth = {}
    for name, rows in trials["trials"].items():
        third[name] = hash_value(partial_scores.decisions(orders, rows))
        history = partial_scores.ordered(orders)
        fourth[name] = {str(n): hash_value(support_sets.all_choices(history[:n], rows))
                        for n in (40, len(history))}
    return hash_value([hash_value(trials), hash_value(orders), second, third, fourth])


def recount(read: Callable[[str], Row]) -> Row:
    orders, prior = read("outcome-orders"), read("procedures")
    reports, keys = {}, {}
    for split, names in step_inputs.SPLITS.items():
        data, grades = read("steps-" + split), read("steps-scores-" + split)
        files = {source + "-" + stage for k in names for source, stage, _, _ in [TRIALS[k]]}
        models = {name: read(name) for name in sorted(files)}
        one = step_scores.replay(data, grades, prior, models, split)
        two = outcome_scores.replay(orders, data, grades, prior, models, one, split)
        three, four = {}, {}
        for name in names:
            second = two["reports"][name]
            third = partial_scores.recount(orders, data, grades, models, name, one[name], second)
            last = support_scores.recount(orders, data, grades, models, name, one[name], third)
            three[name], four[name] = third["predictions"], last["predictions"]
            reports[name] = {
                "first": {**one[name], "tests": first_gates(one[name]["results"]["400"])},
                "outcomes": second, "partial": third, "support": last,
                "scope": scope_study.replay(orders, data, grades, models, name),
            }
        keys[split] = hash_value([hash_value(data), hash_value(orders), two["predictions"],
                                  three, four])
    pin(read("operation-lock"), keys)
    selected = reports["main"], reports["next"]
    revisions = ("first", "outcomes", "partial", "support")
    return {"trials": reports, "reviewable": len(orders["sequences"]["0"]["active"]),
            "both_over_model": {k: all(p[k]["tests"]["model"] for p in selected)
                                for k in revisions},
            "both_over_manual": {k: all(p[k]["tests"]["expert"] for p in selected)
                                 for k in revisions}}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Preparing", folder.name, flush=True)

    def read(key: str) -> Row:
        return json.loads((RESULTS / (key + ".json")).read_bytes())

    prior, orders = read("procedures"), read("outcome-orders")
    runs = {k: _predictions(orders, read("steps-" + k), prior, k) for k in step_inputs.SPLITS}
    save(folder / "operation-lock.json", seal(runs))
    print("Choices", hash_value(runs))


if __name__ == "__main__":
    main()
