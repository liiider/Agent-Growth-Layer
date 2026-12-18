"""Recheck private-on-disk public QA outputs with separate normalization and scoring code."""

import argparse
import json
import unicodedata
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import adaptive_answers, answers, costing, effect, queue_study
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS


def _terms(text: str) -> list[str]:
    raw = unicodedata.normalize("NFKC", text).lower()
    joined = "".join(c if c.isalnum() else " " for c in raw)
    return [w for w in joined.split() if w not in ("an", "a", "the")]


def independently_grade(text: str, aliases: list[str]) -> tuple[int, int, int, bool]:
    output = _terms(text)
    if output == ["unknown"]:
        output = []
    scores = []
    for alias in aliases:
        expected = _terms(alias)
        same = bool(output) and output == expected
        shared = sum(min(expected.count(t), output.count(t)) for t in set(output))
        ratio = Fraction(2 * shared, max(1, len(expected) + len(output)))
        scores.append((ratio, same, (len(output), len(expected), shared, same)))
    return max(scores, key=lambda item: item[:2])[2]


def inspect_calls(
    requests: Iterator[answers.Request], calls: list[Row], archive: list[Row],
    references: dict[str, list[str]],
) -> int:
    for ((key, arm), prompt), call, public in zip(requests, calls, archive, strict=True):
        check(public["id"] == call["id"] == key and public["arm"] == call["arm"] == arm
              and public["prompt_sha256"] == call["prompt_sha256"] == hash_value(prompt)
              and hash_value(call["reply"]) == public["answer_sha256"]
              and all(public[k] == call[k] for k in (
                  "input_tokens", "output_tokens", "elapsed_us", "finish",
              )), "Different local response or measurement")
        expected = independently_grade(call["reply"], references[key])
        measured = tuple(public[k] for k in ("prediction", "reference", "overlap", "exact"))
        check(measured == expected and public["abstained"] is (expected[0] == 0),
              "Different independent short-answer grade")
    return len(calls)


def inspect_source(name: str, stage: str, inputs: Path, capture: Path) -> int:
    selector = {"adaptive": "adaptive.json", "effect": "effect.json",
                "queue": "queue.json"}.get(stage, "robustness.json")
    host = json.loads((RESULTS / selector).read_bytes())
    locks = host["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", locks["inputs"])
    refs = answers.verified(inputs / f"{name}-references.json", locks["references"])
    if stage == "adaptive":
        requests = adaptive_answers.schedule(items, host["summary"][name])
    elif stage in ("effect", "queue"):
        requests = effect.schedule(items)
    elif stage == "cost":
        policy = json.loads((RESULTS / "budgets.json").read_bytes())
        requests = costing.schedule(items, policy["summary"][name])
    else:
        requests = answers.create(items)
    filename = f"{name}-{stage}.json"
    archive = json.loads((RESULTS / filename).read_bytes())
    local = json.loads((capture / filename).read_bytes())
    check(hash_value(archive) == hash_value(local), "Different local and published captures")
    journal = capture / "calls.jsonl"
    calls = []
    if archive["rows"] or journal.exists():
        with journal.open(encoding="utf8") as f:
            calls = [json.loads(line) for line in f]
    return inspect_calls(requests, calls, archive["rows"], refs)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--stage", choices=("answers", "cost", "adaptive", "effect", "queue"),
                     required=True)
    cli.add_argument("--source", choices=FILES, nargs="+")
    args = cli.parse_args()
    expected = list(effect.SIZES if args.stage == "effect" else FILES)
    if args.stage == "queue":
        expected = [queue_study.NAME]
    targets = args.source or expected
    check(len(set(targets)) == len(targets) and set(targets) <= set(expected), "Invalid sources")
    total = 0
    for name in targets:
        # An interrupted run cannot be mixed with a complete one.
        results = list((args.out / name).glob(f"*/{name}-{args.stage}.json"))
        check(len(results) == 1, "Choose a directory with one completed run per source")
        count = inspect_source(name, args.stage, args.inputs, results[0].parent)
        print(name, count, "calls matched")
        total += count
    print(total, "locally recounted")


if __name__ == "__main__":
    main()
