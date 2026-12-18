"""Estimate bias from partial confirmations, visible-only feedback and incorrect reports."""

import argparse
import json
from dataclasses import replace
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.ranking import Entry, Fit, learn
from scripts.value.robust_study import baseline, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

ARMS = ("one", "raw", "displayed", "error10", "error25")


def samples(history: list[Entry], fixed: str) -> dict[str, list[Entry]]:
    subsets: dict[str, list[Entry]] = {arm: [] for arm in ARMS}
    valid = []
    for index, row in enumerate(history):
        available = row.gold.intersection(row.pool.ids)
        if not available:
            continue
        valid.append(row)
        ordered = sorted(available, key=lambda key: hash_value(["one", index, key]))
        for arm, choices in (("one", row.pool.ids), ("raw", row.pool.order["raw"][:5]),
                             ("displayed", row.pool.order[fixed][:5])):
            for key in ordered:
                if key in choices:
                    subsets[arm].append(replace(row, gold=frozenset([key])))
                    break

    shuffle = sorted(range(len(valid)), key=lambda i: hash_value(["noise", i]))
    for rate in (10, 25):
        biased = list(subsets["one"])
        for index in shuffle[:len(valid) * rate // 100]:
            item = valid[index]
            remaining = set(item.pool.ids).difference(item.gold)
            if remaining:
                wrong = min(remaining, key=lambda key: hash_value(["alternative", index, key]))
                biased[index] = replace(item, gold=frozenset([wrong]))
        subsets[f"error{rate}"] = biased
    return subsets


def simulate(items: list[Entry], plans: list[Row], *, fit: Fit = learn) -> Row:
    positions: list[Row] = [{} for _ in items]
    log = []
    for held in range(FOLDS):
        _, team, _, _ = crossfit(held)
        history = [x for x in items if x.fold in team]
        indices = [i for i, row in enumerate(items) if row.fold == held]
        groups = samples(history, plans[held]["fixed"])
        audit = {}
        for arm, train in groups.items():
            replaced = 0
            if arm.startswith("error"):
                replaced = sum(r.gold != clean.gold
                               for r, clean in zip(train, groups["one"], strict=True))
            predicted, _ = fit(train, [items[i].pool for i in indices])
            for idx, order in zip(indices, predicted, strict=True):
                check(len(order) == len(set(order)) <= 10
                      and set(order) <= set(items[idx].pool.ids), "Unrecognized prediction")
                positions[idx][arm] = [rank for rank, doc in enumerate(order, 1)
                                       if doc in items[idx].gold]
            audit[arm] = {"positive": len(train), "skipped": len(history) - len(train),
                          "replaced": replaced}
        log.append(audit)
    return {"ranks": positions, "log": log}


def score(rows: list[Row], plans: list[Row], data: Row) -> Row:
    check(len(data["log"]) == FOLDS, "Missing audits")
    paired = []
    for row, ranks in zip(rows, data["ranks"], strict=True):
        check(set(ranks) == set(ARMS), "Missing policy")
        policy = plans[row["fold"]]["fixed"]
        paired.append({**row, "positions": {**ranks, "reference": row["positions"][policy]}})
    ref = score_rows(paired, "reference")
    results = {}
    for arm in ARMS:
        counts = {"positive": 0, "skipped": 0, "replaced": 0}
        sizes = []
        for i, group in enumerate(data["log"]):
            _, contributors, _, _ = crossfit(i)
            source = [r for r in rows if r["fold"] in contributors]
            if arm in ("raw", "displayed"):
                field = "raw" if arm == "raw" else plans[i]["fixed"]
                used = sum(any(rank <= 5 for rank in r["positions"][field]) for r in source)
            else:
                used = sum(r["available"] > 0 for r in source)
            sizes.append(used)
            item = group[arm]
            max_changed = used * {"error10": 10, "error25": 25}.get(arm, 0) // 100
            check(set(item) == set(counts) and all(type(v) is int for v in item.values())
                  and item["positive"] == used and item["skipped"] == len(source) - used
                  and 0 <= item["replaced"] <= max_changed, "Wrong historical sample")
            for key in counts:
                counts[key] += item[key]
        metrics = score_rows(paired, arm)
        signal = metrics["all5"] + 1e-12 >= ref["all5"] + 0.05 and (
            metrics["recall5"] >= ref["recall5"])
        results[arm] = {**metrics, **counts, "sizes": sizes, "signal": signal}
    return results


def replay(doc: Row, original: Row) -> Row:
    check(doc["protocol"] == "partial-feedback-1" and doc["ranking"] == hash_value(original)
          and set(doc["studies"]) == set(FILES), "Different feedback study")
    return {name: score(original["studies"][name]["rows"], original["summary"][name]["selection"],
                        doc["studies"][name]) for name in FILES}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original = baseline()
    if args.replay:
        doc = json.loads(args.replay.read_bytes())
    else:
        audit = json.loads(BASELINE.read_bytes())["datasets"]
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        studies = {}
        for name in FILES:
            entries = load_inputs(args.root, name, audit[name])
            studies[name] = simulate(entries, original["summary"][name]["selection"])
            print(name, "complete", flush=True)
        doc = {"protocol": "partial-feedback-1", "ranking": hash_value(original),
               "studies": studies}
        doc["summary"] = replay(doc, original)
        save(folder / "sparse.json", doc)
    result = replay(doc, original)
    check(doc["summary"] == result, "Incorrect sparse summary")
    for name, summary in result.items():
        print(name, {k: [round(v["all5"], 4), round(v["recall5"], 4),
                         v["positive"], v["replaced"], v["signal"]] for k, v in summary.items()})


if __name__ == "__main__":
    main()
