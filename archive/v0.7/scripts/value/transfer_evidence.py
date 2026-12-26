"""Run the five public sources offline or recount only the saved positions and fold audit."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, Case, batches, verify
from benchmark.protocol import canonical, check, hash_value
from scripts.value.candidates import Pool, retrieve
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, combine, crossfit, fold_map
from scripts.value.ranking import PACKAGES, PARAMS, TREES, Entry, fit_folds
from scripts.value.team import elapsed, fresh

BASELINE = Path(__file__).resolve().parents[2] / "docs/testing/v0.5/public-summary.json"
META = {"protocol": "public-coworkers-1", "parameters": PARAMS, "packages": PACKAGES,
        "trees": TREES}


def _original(case: Case, ranked: list[int]) -> Row:
    result: Row = {"id": case.id, "category": case.category}
    if case.skip:
        return {**result, "skip": case.skip}
    result.update(gold=sorted(case.gold), ranked=ranked)
    for k in (5, 10):
        hits = len(case.gold.intersection(ranked[:k]))
        result[f"recall@{k}"] = hits / len(case.gold)
        result[f"all@{k}"] = int(hits == len(case.gold))
    return result


def load_inputs(root: Path, name: str, reference: Row) -> list[Entry]:
    check(verify(root, name) == reference["sha256"], "Unexpected public files")
    original: list[Row] = []
    inputs: list[tuple[Pool, Case, str]] = []
    for docs, cases in batches(root, name):
        pools = iter(retrieve(name, docs, [c.question for c in cases if not c.skip]))
        conversation = hash_value(docs) if name == "locomo" else None
        for case in cases:
            if case.skip:
                original.append(_original(case, []))
                continue
            pool = next(pools)
            original.append(_original(case, pool.order["raw"]))
            group = conversation or hash_value(re.findall(r"[^\W_]+", case.question.lower()))
            inputs.append((pool, case, group))
        check(next(pools, None) is None, "Unexpected candidates")
    check(hash_value(original) == reference["cases_sha256"], "V0.5 baseline changed")
    split = fold_map(group for _, _, group in inputs)
    return [Entry(pool, item.gold, split[group]) for pool, item, group in inputs]


def check_audit(rows: list[Row], audit: list[Row]) -> None:
    check(len(audit) == FOLDS * 2, "Missing model records")
    counts = Counter(r["fold"] for r in rows)
    for i in range(FOLDS):
        single, team, valid, held = crossfit(i)
        settings = (("personal", [single], [held]), ("team", list(team), [held, valid]))
        for index, (arm, train, predict) in enumerate(settings):
            item = audit[i * 2 + index]
            check(item["held"] == held and item["arm"] == arm
                  and item["train_folds"] == train and item["predict_folds"] == predict
                  and item["examples"] == sum(counts[f] for f in train)
                  and item["predicted"] == sum(counts[f] for f in predict)
                  and bool(re.fullmatch(r"[0-9a-f]{64}", item["artifact"]))
                  and 0 < item["relevant"] < item["samples"] and item["candidates_scored"] > 0
                  and item["training_us"] > 0 and item["prediction_us"] > 0, "Invalid fold audit")


def run(root: Path, reference: Row, name: str) -> Row:
    start = perf_counter_ns()
    entries = load_inputs(root, name, reference)
    prep = elapsed(start)
    print(name, "exact baseline verified", len(entries), flush=True)
    rows, reports = fit_folds(entries)
    return {"sha256": reference["sha256"], "original": reference["cases_sha256"],
            "preparation_us": prep, "rows": rows, "models": reports}


def replay(sample: Row) -> Row:
    controls = json.loads(BASELINE.read_bytes())["datasets"]
    check(sample["meta"] == META and set(sample["studies"]) == set(FILES) == set(controls),
          "Unexpected study or inputs")
    scores = {}
    for name, original in controls.items():
        item = sample["studies"][name]
        check(item["sha256"] == original["sha256"] and item["original"] == original["cases_sha256"]
              and len(item["rows"]) == original["scored"] and item["preparation_us"] > 0,
              "Wrong source or coverage")
        check_audit(item["rows"], item["models"])
        result = combine(item["rows"])
        for k, v in result["arms"]["raw"].items():
            field = re.sub(r"(\d+)$", r"@\1", k)
            check(abs(v - original[field]) < 1e-10, "Baseline drift")
        scores[name] = {
            **result, "skip": original["skipped"], "total": original["total"],
            "training_us": sum(m["training_us"] for m in item["models"]),
            "prediction_us": sum(m["prediction_us"] for m in item["models"]),
            "preparation_us": item["preparation_us"],
        }
    return scores


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    payload: Row
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        baseline = json.loads(BASELINE.read_bytes())["datasets"]
        studies = {}
        for name in FILES:
            studies[name] = run(args.root, baseline[name], name)
            print(name, "complete", flush=True)
        payload = {"meta": META, "studies": studies}
        payload["summary"] = replay(payload)
        with (folder / "ranking.json").open("x", encoding="utf8", newline="\n") as stream:
            stream.write(canonical(payload) + "\n")
    summary = replay(payload)
    check(summary == payload["summary"], "Different summary from archived ranks")
    for name, result in summary.items():
        print(name, result["scored"], {k: round(v["all5"], 4) for k, v in result["arms"].items()},
              "strong", result["strong"])


if __name__ == "__main__":
    main()
