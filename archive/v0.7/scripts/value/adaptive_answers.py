"""Paired short answers for a separate question subset and a scoped length recommendation."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from typing import TextIO

from benchmark.datasets import FILES
from benchmark.protocol import canonical, check, hash_value
from scripts.value import adaptive_study, answers
from scripts.value.adaptive import ARMS
from scripts.value.answer_scoring import paired_changes, summarize, verify
from scripts.value.answers import Choose, Request
from scripts.value.costing import increment, thresholds
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.strong import recipient
from scripts.value.team import fresh

META = {"protocol": "adaptive-answers-1", "generation": answers.META}


def _order(key: str) -> list[str]:
    return sorted(ARMS, key=lambda arm: hash_value(["adaptive-answers-1", key, arm]))


def schedule(items: list[Row], controls: Row) -> Iterator[Request]:
    for item, rule in zip(items, controls["sample"], strict=True):
        for arm in _order(item["id"]):
            source = {"I": "P", "D": "T" if rule["team"] else "S"}.get(arm, "S")
            check(rule[arm] <= len(item["passages"][source]), "Shorter input than expected")
            yield (item["id"], arm), answers.render(item, source, rule[arm])


def collect(items: list[Row], controls: Row, choose: Choose, stream: TextIO) -> None:
    answers.record(schedule(items, controls), choose, stream)


def grade(
    items: list[Row], controls: Row, refs: dict[str, list[str]], calls: list[Row],
) -> list[Row]:
    limits = {item["id"]: row for item, row in zip(items, controls["sample"], strict=True)}
    return [{**answers.mark(req, row, refs), "passages": limits[req[0][0]][req[0][1]]}
            for req, row in zip(schedule(items, controls), calls, strict=True)]


def measure(graded: list[Row], ids: list[str], controls: Row) -> Row:
    check(len(ids) == len(set(ids)) == len(controls["sample"]), "Mismatched adaptive sample")
    expected = [(key, arm, limits) for key, limits in zip(ids, controls["sample"], strict=True)
                for arm in _order(key)]
    groups: dict[str, list[Row]] = {k: [] for k in ARMS}
    for record, (key, arm, policy) in zip(graded, expected, strict=True):
        check(record["id"] == key and record["arm"] == arm and record["passages"] == policy[arm],
              "Unpaired measurement")
        verify(record, with_clips=False)
        groups[arm].append(record)
    for i, rule in enumerate(controls["sample"]):
        by_length = {}
        for arm in ("BHL" if rule["team"] else "BHLD"):
            item = groups[arm][i]
            check(by_length.setdefault(rule[arm], item["prompt_sha256"]) == item["prompt_sha256"],
                  "Expected identical fixed prefixes")
    arms = {k: summarize(v, with_clips=False) for k, v in groups.items()}
    return {
        "arms": arms, "n": len(ids), "calls": len(graded),
        "vs": {k: paired_changes(group, groups["D"]) for k, group in groups.items() if k != "D"},
        "savings": {k: thresholds(arms[k], arms["D"], controls["preserved"][k]) for k in "BH"},
        "learned": increment(arms["D"], arms["L"], 0.05),
        "shared": increment(arms["D"], arms["I"], 0.02),
    }


def replay(result: Row, study: Row) -> Row:
    name = result["source"]
    check(name in FILES and result["meta"] == META and result["study"] == hash_value(study),
          "Different experiment")
    ids = [x["id"] for x in study["studies"][name]["links"]]
    return measure(result["rows"], ids, study["summary"][name])


def run(name: str, inputs: Path, runtime: Path, weights: Path, out: Path, study: Row) -> None:
    controls = study["summary"][name]
    locks = study["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", locks["inputs"])
    folder = fresh(out / name)
    print("Adaptive", name, folder.name, flush=True)
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        collect(items, controls, lambda p: answers.complete(client, p), stream)
    refs = answers.verified(inputs / f"{name}-references.json", locks["references"])
    with journal.open(encoding="utf8") as trace:
        calls = [json.loads(line) for line in trace]
    payload = {"source": name, "meta": META, "study": hash_value(study),
               "rows": grade(items, controls, refs, calls)}
    payload["summary"] = replay(payload, study)
    save(folder / f"{name}-adaptive.json", payload)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--source", choices=FILES, nargs="+", default=list(FILES))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--replay", type=Path, nargs="+")
    args = cli.parse_args()
    study = json.loads((RESULTS / "adaptive.json").read_bytes())
    check(adaptive_study.replay(study, baseline()) == study["summary"], "Changed sample")
    if args.replay:
        for path in args.replay:
            result = json.loads(path.read_bytes())
            summary = replay(result, study)
            check(summary == result["summary"], "Different adaptive results")
            print(result["source"], canonical(summary))
    else:
        if not args.inputs or not args.out or len(set(args.source)) != len(args.source):
            cli.error("Choose inputs, output and distinct sources")
        for name in args.source:
            run(name, args.inputs, args.runtime, args.weights, args.out, study)
            print(name, "complete", flush=True)


if __name__ == "__main__":
    main()
