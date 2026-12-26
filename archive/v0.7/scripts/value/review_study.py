"""Run a fixed-effort public feedback trial with independently reviewed additions."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from agent_growth import GrowthEngine

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import amend, review_audit, review_queue
from scripts.value.decisions import Row
from scripts.value.effect_study import inputs
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry, learn
from scripts.value.robust_study import save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs


def capture(name: str, entries: list[Entry], plans: list[Row], engine: GrowthEngine) -> Row:
    positions: list[Row] = [{} for _ in entries]
    log = []
    for held in range(FOLDS):
        field = plans[held]["fixed"]
        _, workers, _, _ = crossfit(held)
        history = [r for r in entries if r.fold in workers]
        indices = [i for i, row in enumerate(entries) if row.fold == held]
        observed = review_queue.reviewable(history, field)
        possible = {
            "sixth": sum(len(r.pool.order[field]) > 5 for r in observed.values()),
            "extra": sum(bool(set(r.pool.ids).difference(r.pool.order[field][:5]))
                         for r in observed.values()),
        }
        offers = review_queue.build(observed, field, workers)
        groups = {}
        replacements: dict[str, dict[int, int]] = {"visible": {}}
        for arm, offers_for_arm in offers.items():
            replacements[arm], groups[arm] = review_queue.evaluate(history, field, offers_for_arm)
        verified, proofs, retire = amend.reviewed(
            engine, name, held, "fixed", field, history, replacements["shown"],
        )
        check(verified == replacements["shown"], "Mismatched reviewed set")
        replacements["shown"] = verified
        for arm, additions in replacements.items():
            train = [replace(item, gold=frozenset([additions[i]])) if i in additions else item
                     for i, item in observed.items()]
            ranks, _ = learn(train, [entries[i].pool for i in indices])
            for idx, order in zip(indices, ranks, strict=True):
                check(len(set(order)) == len(order) <= 10
                      and set(order) <= set(entries[idx].pool.ids),
                      "Changed candidate pool")
                positions[idx][arm] = [j for j, v in enumerate(order, 1) if v in entries[idx].gold]
        log.append({"possible": possible, "count": len(observed), "groups": groups,
                    "proofs": proofs, "retired": retire()})
        print(name, "round", held, "complete", flush=True)
    return {"log": log, "positions": positions}


def replay(data: Row, original: Row, previous: Row) -> Row:
    check(data["protocol"] == "one-document-review-1" and set(data["studies"]) == set(FILES)
          and data["prior"] == hash_value(previous) and previous["ranking"] == hash_value(original),
          "Different source or model setup")
    return {
        n: review_audit.measure(
            original["studies"][n]["rows"], original["summary"][n]["selection"],
            previous["studies"][n]["fixed"], data["studies"][n],
        ) for n in FILES
    }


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
        studies = {}
        refs = json.loads(BASELINE.read_bytes())["datasets"]
        for name in FILES:
            entries = load_inputs(args.root, name, refs[name])
            plans = original["summary"][name]["selection"]
            trial = capture(name, entries, plans, GrowthEngine(folder / f"{name}.db"))
            save(folder / f"{name}.json", trial)
            studies[name] = trial
        data = {"protocol": "one-document-review-1", "prior": hash_value(prior), "studies": studies}
        data["summary"] = replay(data, original, prior)
        save(folder / "review.json", data)
    results = replay(data, original, prior)
    check(results == data["summary"], "Inconsistent queue or retrieval counts")
    for name, row in results.items():
        print(name, row["signal"], {k: (v["accepted"], round(v["all5"], 4))
                                    for k, v in row["arms"].items()})


if __name__ == "__main__":
    main()
