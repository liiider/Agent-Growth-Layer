"""Compare inquiry allocations with the same exam conditions and a single joint budget."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import (
    allocate,
    onboard_run,
    onboarding,
    panel_study,
    probe_scores,
    probes,
    review_panel,
)
from scripts.value import probe_study as study
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

LIMITS = (30, 45, 60, 1000)
ARMS = (*allocate.CHOOSERS, "own")
PRIMARY = "joint.60"


def prefer(
    trial: Row, control: Row, used: int, baseline: int, *, margin: int = 0,
) -> bool:
    return (used <= baseline and trial["correct"] >= control["correct"] + margin
            and trial["wrong"] <= control["wrong"])


def serve(rules: Row, batch: list[Row], key: str) -> Row:
    probes._check(batch)
    return {r["id"]: onboarding.choice(
        rules.get(r.get("role", ""), {}) if key == "own" else rules, r,
    ) for r in batch}


def _all(
    pool: list[Row], grades: Row, truth: dict[str, str], held: int, seed: int,
) -> tuple[Row, Counter[str], str]:
    _, learn, valid, _ = crossfit(held)
    original = [study._strip(r) for r in pool if r["fold"] in learn]
    validation = [study._strip(r) for r in pool if r["fold"] == valid]
    ids = panel_study.choose(review_panel.sequences(original, seed))["complete"]
    paid = set()

    def ask(key: str) -> Row:
        paid.add(key)
        return grades[key]

    onboarding.train(original, ids, validation, truth, ask, "fill", seed)
    available = original + validation
    tests = [q for q in available if q["id"] in paid]
    all_else = [q for q in available if q["id"] not in paid and probes.separation(q)]
    teach = [q["id"] for q in all_else]
    rules, counts = onboarding.train(all_else, teach, tests, truth, grades.__getitem__, "all", seed)
    check(counts["checks"] <= len(paid), "Additional tests")
    counts.update({"total": len(paid) - counts["checks"], "checks": len(paid) - counts["checks"]})
    return rules, counts, hash_value([teach, sorted(paid)])


def _units(
    cases: list[Row], truth: dict[str, str], grades: Row, held: int, seed: int,
) -> tuple[Row, list[Row]]:
    old = [q for q in cases if q["fold"] != held]
    batch = [study._strip(q) for q in cases if q["fold"] == held]
    earlier = [study._strip(q) for q in old]
    check({q["id"] for q in earlier}.isdisjoint(q["id"] for q in batch), "Training overlap")
    team = allocate.schedule(earlier, seed, separate=False)
    single = allocate.schedule(earlier, seed, separate=True)
    decisions = {}
    for key in ARMS:
        plan = single if key == "own" else team
        for limit in LIMITS:
            decisions[f"{key}.{limit}"] = allocate.assign(
                plan, key, limit, seed, truth, grades.__getitem__,
            )
    decisions["all"] = _all(old, grades, truth, held, seed)
    return decisions, batch


def run(
    read: probe_scores.Read, folder: Path | None = None, prior: Row | None = None,
) -> tuple[Row, Row]:
    raw, _, grades, truth = probe_scores.validate(read)
    cases = raw[WIKI]
    earlier = read("onboarding")["summary"]
    results, live, primary = {}, {}, {}
    for seed in study.SEEDS:
        totals: dict[str, Counter[str]] = {}
        forecast, locks = {}, []
        for held in range(FOLDS):
            records, batch = _units(cases, truth, grades[WIKI], held, seed)
            if seed == 0 and (folder is not None or prior is not None):
                rules = records[PRIMARY][0]
                if folder is not None:
                    live[str(held)] = onboard_run._live(folder, batch, rules, held)
                    print("Completed fold", held, flush=True)
                elif prior is not None:
                    live[str(held)] = prior[str(held)]
                onboard_run._audit(batch, rules, live[str(held)])
            locks.append(hash_value(records))
            for key, (roster, cost, _) in records.items():
                totals.setdefault(key, Counter()).update(cost)
                guesses = serve(roster, batch, key.split(".")[0])
                forecast.setdefault(key, {}).update(guesses)
        metrics = {k: probe_scores.direct(cases, f, truth) for k, f in forecast.items()}
        past = earlier[str(seed)]
        main = metrics[PRIMARY]
        better = prefer(main, past["results"]["D"], totals[PRIMARY]["total"],
                        past["costs"]["D"]["total"])
        vs = {k: prefer(main, metrics[k], totals[PRIMARY]["total"], 60 * FOLDS, margin=10)
              for k in metrics
              if k != PRIMARY and (k.endswith(".60") or k == "all")}
        results[str(seed)] = {"locks": locks, "costs": totals, "results": metrics,
                              "previous": better, "vs": vs, "choices": hash_value(forecast)}
        if seed == 0:
            primary = forecast
    return {"source": hash_value(grades), "summary": results, "receipts": live}, primary


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Independent", folder.name, flush=True)

    def read(name: str) -> Row:
        return json.loads((RESULTS / (name + ".json")).read_bytes())

    record, _ = run(read, folder)
    save(folder / "allocation.json", record)


if __name__ == "__main__":
    main()
