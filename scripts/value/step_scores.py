"""Pair locked read-only procedures with measured fallback calls and account for errors."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import fmean

from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring as metrics
from scripts.value import answers, procedure_scores, step_inputs, step_policy
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import SOURCES, TRIALS, controls
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh


def validate(tasks: list[Row], calls: list[Row], grades: Row) -> None:
    check(grades.keys() == {r["id"] for r in tasks if r.get("options")}, "Missing scores")
    for q, old in zip(tasks, calls, strict=True):
        procedure_scores._aligned(q, old, grades.get(q["id"], {}))


def _differences(before: list[Row], after: list[Row]) -> Row:
    pairs = [(x["exact"], y["exact"]) for x, y in zip(before, after, strict=True)]
    return {"gain": pairs.count((False, True)), "loss": pairs.count((True, False))}


def compare(
    history: list[Row], tasks: list[Row], calls: list[Row], grades: Row, choices: Row,
    *, focus: str = "parts",
) -> Row:
    answers_by_arm = {}
    results = {}
    total = sum(v["input_tokens"] for v in calls)
    n = len(calls)
    for name, selected in choices.items():
        changed, outcomes, unseen = [], [], []
        unlearned = rescuable = wrong = 0
        for row, base, path in zip(tasks, calls, selected, strict=True):
            options = grades.get(row["id"], {})
            result = options.get(path)
            if result is None:
                outcomes.append(base)
                unlearned += path is None
                continue
            changed.append(base)
            outcomes.append(result)
            wrong += not result["exact"]
            if not result["exact"] and any(v["exact"] for v in options.values()):
                rescuable += 1
            if step_policy.unseen(history, row, path):
                unseen.append(result["exact"])
        answers_by_arm[name] = outcomes
        delta = _differences(calls, outcomes)
        correct = sum(v["exact"] for v in outcomes)
        saved = sum(v["input_tokens"] for v in changed)
        f1 = fmean(map(metrics._f1, outcomes))
        good = delta["gain"] >= 2 * delta["loss"] and f1 >= fmean(map(metrics._f1, calls))
        results[name] = {
            "n": n, "correct": correct, "f1": f1, **delta, "replaced": len(changed),
            "still_wrong": wrong - delta["loss"], "replaced_wrong": wrong,
            "unlearned": unlearned, "unreadable": n - unlearned - len(changed),
            "alternative_correct": rescuable, "unseen": len(unseen), "unseen_exact": sum(unseen),
            "input_saved": saved, "output_saved": sum(v["output_tokens"] for v in changed),
            "time_saved_us": sum(v["elapsed_us"] for v in changed),
            "signal": good and 10 * (delta["gain"] - delta["loss"]) >= n
            and 100 * saved >= 15 * total,
        }
    target = results[focus]
    vs = {}
    for key, outcomes in answers_by_arm.items():
        control = results[key]
        meets = (100 * (target["correct"] - control["correct"]) >= 2 * n
                 and target["f1"] >= control["f1"])
        vs[key] = {**_differences(outcomes, answers_by_arm[focus]), "better": meets}
    return {"arms": results, "vs": vs}


def replay(bundle: Row, grades: Row, prior: Row, models: Row, split: str) -> Row:
    plans = step_inputs.replay(bundle, prior, split)
    check(grades["inputs"] == hash_value(bundle) and grades["scores"].keys() == plans.keys(),
          "Wrong step scores")
    reports = {}
    for name, by_size in plans.items():
        source, stage, arm, size = TRIALS[name]
        calls = [v for v in models[f"{source}-{stage}"]["rows"] if v["arm"] == arm]
        tasks = bundle["trials"][name]
        scores = grades["scores"][name]
        check(len(calls) == size, "Missing comparison calls")
        validate(tasks, calls, scores)
        reports[name] = {
            "baseline": metrics.summarize(calls, with_clips=False),
            "results": {s: compare(bundle["history"][:int(s)], tasks, calls, scores, picks)
                        for s, picks in by_size.items()},
        }
    return reports


def grade(bundle: Row, vault: Row, sources: dict[str, Path]) -> Row:
    studies = controls()
    scores = {}
    check(vault.keys() == bundle["trials"].keys(), "Different trials")
    for name, rows in bundle["trials"].items():
        source, stage, _, _ = TRIALS[name]
        refs = answers.verified(sources[stage] / f"{source}-references.json",
                                studies[stage][source]["references"])
        check(vault[name].keys() == refs.keys() == {r["id"] for r in rows}, "Different tasks")
        results = {}
        for row in rows:
            key = row["id"]
            options = vault[name][key]
            marks = {op: metrics.evaluate(value, refs[key]) for op, value in options.items()}
            check({k: v["prediction_sha256"] for k, v in marks.items()} == row.get("options", {}),
                  "Candidate changed after prediction")
            if marks:
                results[key] = marks
        scores[name] = results
    return {"inputs": hash_value(bundle), "scores": scores}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--split", choices=step_inputs.SPLITS, required=True)
    cli.add_argument("--local", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    for stage in SOURCES:
        cli.add_argument("--" + stage, type=Path)
    args = cli.parse_args()
    bundle_name = f"steps-{args.split}.json"
    sample = json.loads((RESULTS / bundle_name).read_bytes())
    local = json.loads((args.local / bundle_name).read_bytes())
    check({**local, "time_us": sample["time_us"]} == sample, "Original input changed")
    step_inputs.replay(sample, json.loads((RESULTS / "procedures.json").read_bytes()), args.split)
    folder = fresh(args.out)
    print("Scoring", folder.name, flush=True)
    scores = grade(sample, json.loads((args.local / "local-values.json").read_bytes()),
                   {k: getattr(args, k) for k in SOURCES})
    save(folder / f"steps-scores-{args.split}.json", scores)
    counts = Counter(key for k in scores["scores"].values() for key in k)
    print("Tasks with options", sum(counts.values()))


if __name__ == "__main__":
    main()
