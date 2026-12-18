"""Recheck private-on-disk public QA outputs with separate normalization and scoring code."""

import argparse
import json
import unicodedata
from collections import Counter
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value import adaptive_answers, answers, costing, effect, queue_study, time_answers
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


def _presence(aliases: list[str], before: list[str], after: list[str]) -> str:
    names = [tokens for alias in aliases if (tokens := _terms(alias))]
    if ["yes"] in names or ["no"] in names:
        return "boolean"

    def present(passages: list[str]) -> bool:
        for passage in passages:
            words = _terms(passage)
            for name in names:
                if any(words[i:i + len(name)] == name for i in range(len(words) - len(name) + 1)):
                    return True
        return False

    a, b = present(before), present(after)
    if a and b:
        return "both"
    return "before_only" if a else "after_only" if b else "neither"


def passage_changes(
    items: list[Row], refs: dict[str, list[str]], rows: list[Row], before: str, after: str,
) -> Row:
    report: Row = {"count": dict.fromkeys(("same", "order", "content"), 0),
                   "gained": Counter(), "lost": Counter()}
    previous = (r for r in rows if r["arm"] == before)
    current = (r for r in rows if r["arm"] == after)
    for item, left, right in zip(items, previous, current, strict=True):
        check(item["id"] == left["id"] == right["id"], "Different order of test items")
        a, b = (item["passages"][key][:5] for key in (before, after))
        kind = "same" if a == b else "order" if sorted(a) == sorted(b) else "content"
        report["count"][kind] += 1
        if left["exact"] == right["exact"]:
            continue
        changes = report["gained" if right["exact"] else "lost"]
        bad = left if right["exact"] else right
        changes[kind] += 1
        changes[_presence(refs[item["id"]], a, b)] += 1
        changes["clipped_output"] += int(bad["finish"] == "length")
        changes["overlap"] += int(bad["overlap"] > 0)
    return report


def inspect_source(name: str, stage: str, inputs: Path, capture: Path) -> int:
    selector = {"adaptive": "adaptive.json", "effect": "effect.json", "time": "time.json",
                "queue": "queue.json"}.get(stage, "robustness.json")
    host = json.loads((RESULTS / selector).read_bytes())
    locks = host["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", locks["inputs"])
    refs = answers.verified(inputs / f"{name}-references.json", locks["references"])
    if stage == "time":
        requests = time_answers.schedule(items)
    elif stage == "adaptive":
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
    count = inspect_calls(requests, calls, archive["rows"], refs)
    if stage == "time":
        for public, call in zip(archive["rows"], calls, strict=True):
            reference, = refs[public["id"]]
            check(public["day_prediction"] == time_answers.day_digest(call["reply"])
                  and public["day_reference"] == time_answers.day_digest(reference),
                  "Different calendar day")
    pairs = {"answers": ["ST"], "effect": ["VM", "SM"], "queue": ["VM", "SM"]}
    for a, b in pairs.get(stage, []):
        result = passage_changes(items, refs, archive["rows"], a, b)
        print(name, a, b, json.dumps(result, sort_keys=True))
    return count


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--stage", choices=("answers", "cost", "adaptive", "effect", "queue", "time"),
                     required=True)
    cli.add_argument("--source", choices=FILES, nargs="+")
    args = cli.parse_args()
    expected = list(effect.SIZES if args.stage == "effect" else FILES)
    if args.stage == "queue":
        expected = [queue_study.NAME]
    if args.stage == "time":
        expected = [time_answers.NAME]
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
