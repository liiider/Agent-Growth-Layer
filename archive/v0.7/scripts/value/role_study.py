"""Fit specialist, pooled and new-role rankings on the same public assignment."""

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmark.datasets import FILES, batches
from benchmark.protocol import check, hash_value
from scripts.value import roles
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS
from scripts.value.queue_study import inputs
from scripts.value.robust_study import save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

ROSTER = {
    "hotpotqa": {"bridge": 811, "comparison": 189},
    "2wikimultihopqa": {
        "compositional": 413, "comparison": 244, "bridge_comparison": 235, "inference": 108,
    },
    "musique": {"2hop": 518, "3hop": 316, "4hop": 166},
    "locomo": {"2": 320, "3": 89, "1": 278, "4": 840},
    "longmemeval": {
        "single-session-user": 64, "multi-session": 121, "single-session-preference": 30,
        "temporal-reasoning": 127, "knowledge-update": 72, "single-session-assistant": 56,
    },
}


def capture(root: Path, name: str, original: Row) -> Row:
    reference = json.loads(BASELINE.read_bytes())["datasets"][name]
    entries = load_inputs(root, name, reference)
    labels = [roles.role_name(name, c.category)
              for _, cases in batches(root, name) for c in cases if not c.skip]
    check(Counter(labels) == ROSTER[name], "Incorrect role assignments")
    plans = original["summary"][name]["selection"]
    results: Row = {"roles": labels}
    for mode in roles.HISTORIES:
        results[mode] = [roles.fit_round(entries, labels, mode, plans[held]["fixed"], held)
                         for held in range(FOLDS)]
        print(name, mode, "completed", flush=True)
    return results


def replay(data: Row, original: Row, prior: Row) -> Row:
    check(data["protocol"] == "cross-role-1" and data["review"] == hash_value(prior)
          and data["ranking"] == hash_value(original)
          and set(data["studies"]) == set(FILES) == set(ROSTER), "Different source or protocol")
    reports = {}
    for name, study in data["studies"].items():
        check(Counter(study["roles"]) == ROSTER[name], "Incorrect roles")
        plans = original["summary"][name]["selection"]
        rows = original["studies"][name]["rows"]
        previous = prior["studies"][name]["positions"]
        reports[name] = {
            method: roles.measure(study["roles"], study[method], method, rows, plans, previous)
            for method in roles.HISTORIES
        }
    return {"measures": reports, "broad": roles.conclusions(reports)}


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
        for name in FILES:
            studies[name] = capture(args.root, name, original)
            save(folder / f"{name}.json", studies[name])
        data = {"protocol": "cross-role-1", "ranking": hash_value(original),
                "review": hash_value(prior), "studies": studies}
        data["summary"] = replay(data, original, prior)
        save(folder / "roles.json", data)
    result = replay(data, original, prior)
    check(result == data["summary"], "Different role count or score")
    print(result["broad"])


if __name__ == "__main__":
    main()
