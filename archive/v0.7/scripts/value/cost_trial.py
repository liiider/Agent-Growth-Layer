"""Run a calibrated, paired budget study. Recount uses only the public call digests."""

import argparse
import json
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers, budgets
from scripts.value.costing import collect_new, grade_new, measure
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.strong import recipient
from scripts.value.team import fresh

META = {"protocol": "paired-cost-v1", "generation": answers.META}


def replay(data: Row, original: Row, policy: Row, controls: Row) -> Row:
    name = data["source"]
    check(name in FILES and name == original["source"] and data["meta"] == META
          and data["policy"] == hash_value(policy) and data["original"] == hash_value(original),
          "Cost experiment inputs changed")
    check(answers.replay(original, controls) == original["summary"], "Original changed")
    rule = policy["summary"][name]
    keys = list(dict.fromkeys(r["id"] for r in original["rows"]))
    check(keys == [r["id"] for r in policy["link"][name]], "Different order")
    summary = measure(rule, original["rows"], data["rows"])
    check(summary["calls"] == rule["calls"] and summary["eligible"] == rule["shortened"],
          "Unexpected measurements")
    return summary


def run(
    name: str, inputs: Path, runtime: Path, weights: Path, out: Path, original_file: Path,
    policy: Row, controls: Row,
) -> Row:
    rule = policy["summary"][name]
    lock = controls["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", lock["inputs"])
    folder = fresh(out / name)
    print("Cost", name, folder.name, flush=True)
    calls = []
    if rule["calls"]:
        journal = folder / "calls.jsonl"
        with recipient(runtime, weights, folder) as client, (
            journal.open("x", encoding="utf8", newline="\n")
        ) as stream:
            collect_new(items, rule, lambda p: answers.complete(client, p), stream)
        with journal.open(encoding="utf8") as trace:
            calls = [json.loads(line) for line in trace]
    refs = answers.verified(inputs / f"{name}-references.json", lock["references"])
    original = json.loads(original_file.read_bytes())
    payload = {"source": name, "meta": META, "policy": hash_value(policy),
               "original": hash_value(original), "rows": grade_new(items, rule, refs, calls)}
    payload["summary"] = replay(payload, original, policy, controls)
    save(folder / f"{name}-cost.json", payload)
    return payload


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--source", choices=FILES, required=True)
    cli.add_argument("--original", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    path = args.original or RESULTS / f"{args.source}-answers.json"
    policy = json.loads((RESULTS / "budgets.json").read_bytes())
    controls = json.loads((RESULTS / "robustness.json").read_bytes())
    check(budgets.replay(policy, baseline(), controls) == policy["summary"], "Different policy")
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
        check(payload["source"] == args.source, "Wrong source")
        summary = replay(payload, json.loads(path.read_bytes()), policy, controls)
        check(summary == payload["summary"], "Cost summary changed")
        print(canonical(summary))
    else:
        if not args.inputs or not args.out or not path.is_file():
            cli.error("Supply inputs, output and the original answer study")
        run(args.source, args.inputs, args.runtime, args.weights, args.out, path, policy, controls)
        print(args.source, "complete", flush=True)


if __name__ == "__main__":
    main()
