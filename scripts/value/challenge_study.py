"""Probe the 2Wiki signal with matched amounts of history and imperfect review."""

import argparse
import json
import re
from pathlib import Path
from statistics import median

from benchmark.datasets import batches
from benchmark.protocol import check, hash_value
from scripts.value import challenge, review_audit, review_queue
from scripts.value.challenge import ARMS, ERRORS, MATCHED, SALTS
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, _paired, crossfit, score_rows
from scripts.value.queue_study import NAME, inputs
from scripts.value.ranking import Entry, _ranks, learn
from scripts.value.robust_study import save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs


def _groups(root: Path) -> list[str]:
    return [hash_value(re.findall(r"[^\W_]+", case.question.lower()))
            for _, tasks in batches(root, NAME) for case in tasks if not case.skip]


def _round(
    rows: list[Entry], groups: list[str], workers: tuple[int, ...], field: str,
    targets: list[Entry], reference: Row,
) -> tuple[Row, list[Row]]:
    observed = review_queue.reviewable(rows, field)
    offers, parts = challenge.matched(observed, groups, workers, field)
    offers["shown"] = review_queue.build(observed, field, workers)["shown"]
    logs = {k: review_queue.evaluate(rows, field, sequence)[1]
            for k, sequence in offers.items()}
    check(logs["shown"] == reference["groups"]["shown"], "Changed original order")
    assignments = challenge.schedule(logs)
    positions: list[Row] = [{} for _ in targets]
    models = {}
    for arm in ARMS:
        queue = offers[arm if arm in MATCHED else "shown"]
        train = challenge.revise(observed, queue, assignments[arm], arm)
        orders, model = learn(train, [r.pool for r in targets])
        models[arm] = {k: model[k] for k in ("artifact", "samples", "relevant")}
        for target, dst, order in zip(targets, positions, orders, strict=True):
            dst[arm] = _ranks(target, order)
    return {"parts": parts, "offers": {k: logs[k] for k in MATCHED}, "models": models}, positions


def capture(root: Path, original: Row, prior: Row) -> Row:
    entries = load_inputs(root, NAME, json.loads(BASELINE.read_bytes())["datasets"][NAME])
    groups = _groups(root)
    plans = original["summary"][NAME]["selection"]
    record = prior["studies"][NAME]["log"]
    positions: list[Row] = [{} for _ in entries]
    rounds = []
    for held in range(FOLDS):
        _, workers, _, _ = crossfit(held)
        train = [(r, g) for r, g in zip(entries, groups, strict=True) if r.fold in workers]
        test = [i for i, r in enumerate(entries) if r.fold == held]
        audit, output = _round(
            [r for r, _ in train], [g for _, g in train], workers, plans[held]["fixed"],
            [entries[i] for i in test], record[held],
        )
        rounds.append(audit)
        for i, p in zip(test, output, strict=True):
            positions[i] = p
        print("Finished", held, flush=True)
    return {"protocol": "review-challenge-1", "review": hash_value(prior),
            "rounds": rounds, "positions": positions}


def _review(
    trial: Row, original: Row, reference: Row, counts: Row, held: int,
) -> None:
    _, workers, _, _ = crossfit(held)
    history = [r for r in original["studies"][NAME]["rows"] if r["fold"] in workers]
    field = original["summary"][NAME]["selection"][held]["fixed"]
    records = reference["count"]
    parts = trial["parts"]
    check(len(parts) == 6 and [p["worker"] for p in parts] == [w for w in workers for _ in range(2)]
          and sum(p["targets"] for p in parts) == records
          and all(2 <= p["training"] <= 100 and p["targets"] > 0 and len(p["split"]) == 64
                  for p in parts), "Unequal personal and shared evaluation")
    check(set(trial["offers"]) == set(MATCHED) and set(trial["models"]) == set(ARMS),
          "Missing training record")
    logs = {**trial["offers"], "shown": reference["groups"]["shown"]}
    for k in MATCHED:
        review_audit.validate("shown", history, field, logs[k])
    for arm, selected in challenge.schedule(logs).items():
        model = trial["models"][arm]
        samples = trial["models"]["shown"]["samples"]
        check(model["relevant"] == records + (len(selected) if arm.endswith("_add") else 0)
              and model["samples"] == samples - (len(selected) if arm == "omit" else 0)
              and model["samples"] > model["relevant"]
              and bool(re.fullmatch(r"[a-f0-9]{64}", model["artifact"])), "Wrong label totals")
        log = logs[arm if arm in MATCHED else "shown"]
        actual = {r["i"] for r in log if r["accepted"]}
        counts[arm]["accepted"] += len(selected)
        counts[arm]["incorrect"] += len(selected - actual)


def replay(data: Row, original: Row, prior: Row) -> Row:
    check(data["protocol"] == "review-challenge-1" and data["review"] == hash_value(prior)
          and len(data["rounds"]) == FOLDS, "Wrong capture")
    prior_run = prior["studies"][NAME]
    counts = {arm: {"accepted": 0, "incorrect": 0} for arm in ARMS}
    for held, trial in enumerate(data["rounds"]):
        _review(trial, original, prior_run["log"][held], counts, held)
    rows = []
    for row, old, new in zip(original["studies"][NAME]["rows"], prior_run["positions"],
                             data["positions"], strict=True):
        check(set(new) == set(ARMS) and new["shown"] == old["shown"], "Changed evidence")
        rows.append({**row, "positions": {**new, "visible": old["visible"]}})
    base = score_rows(rows, "visible")
    arms = {}
    for arm in ARMS:
        result = score_rows(rows, arm)
        passed = (result["all5"] + 1e-12 >= base["all5"] + .03
                  and result["recall5"] >= base["recall5"])
        arms[arm] = {**counts[arm], **result, **_paired(rows, "visible", arm), "signal": passed}
    noise = {}
    for n in ERRORS:
        cases = [arms[f"noise{n}_{s}"] for s in SALTS]
        scores = [item["all5"] for item in cases]
        noise[str(n)] = {"min": min(scores), "median": median(scores), "max": max(scores),
                         "passed": sum(item["signal"] for item in cases)}
    return {"base": base, "arms": arms, "noise": noise,
            "matched": challenge.worth_sharing(arms["personal"], arms["peers"]),
            "resilient": noise["5"]["passed"] == len(SALTS)}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original, prior = inputs()
    if args.replay:
        data = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        data = capture(args.root, original, prior)
        data["summary"] = replay(data, original, prior)
        save(folder / "challenge.json", data)
    result = replay(data, original, prior)
    check(result == data["summary"], "Unexpected recount")
    print(NAME, result["matched"], result["resilient"], result["noise"])


if __name__ == "__main__":
    main()
