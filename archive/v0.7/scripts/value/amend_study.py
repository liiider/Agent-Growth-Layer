"""Run the matched feedback trial in isolated local databases of simulated owners."""

import argparse
import json
from pathlib import Path

from agent_growth import GrowthEngine

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value.amend import fit_cell, measure
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.sparse import replay as sparse_summary
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

STARTS = {"raw": "raw", "fixed": "displayed"}


def replay(payload: Row, original: Row) -> Row:
    prior = json.loads((RESULTS / "sparse.json").read_bytes())
    check(prior["summary"] == sparse_summary(prior, original), "Missing prior")
    check(payload["protocol"] == "matched-feedback-1" and payload["ranking"] == hash_value(original)
          and set(payload["studies"]) == set(FILES), "Different matched history")
    summary = {}
    for name, groups in payload["studies"].items():
        check(groups.keys() == STARTS.keys(), "Missing alternative")
        summary[name] = {}
        plans = original["summary"][name]["selection"]
        for start, data in groups.items():
            result = measure(original["studies"][name]["rows"], start, plans, data)
            for row, old in zip(data["positions"], prior["studies"][name]["ranks"], strict=True):
                check(row["visible"] == old[STARTS[start]], "Different visible baseline")
            summary[name][start] = result
    return summary


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original = baseline()
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        sources = json.loads(BASELINE.read_bytes())["datasets"]
        studies = {}
        for name in FILES:
            entries = load_inputs(args.root, name, sources[name])
            plans = original["summary"][name]["selection"]
            studies[name] = {}
            for start in STARTS:
                db = GrowthEngine(folder / f"{name}-{start}.db")
                result = fit_cell(entries, name, start, plans, engine=db)
                save(folder / f"{name}-{start}.json", result)
                studies[name][start] = result
        payload = {"protocol": "matched-feedback-1", "ranking": hash_value(original),
                   "studies": studies}
        payload["summary"] = replay(payload, original)
        save(folder / "amend.json", payload)
    results = replay(payload, original)
    check(results == payload["summary"], "Inconsistent matched counts")
    for name, groups in results.items():
        for start, sample in groups.items():
            print(name, start, sample["signal"], sample["approvals"],
                  {k: round(v["all5"], 4) for k, v in sample["arms"].items()})


if __name__ == "__main__":
    main()
