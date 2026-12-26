"""Measure the other 900 prompts in the exact same question/reader setting."""

import argparse
import json
from pathlib import Path

from benchmark.protocol import check, hash_value
from scripts.value import answers, projection_inputs
from scripts.value.decisions import Row
from scripts.value.local_answers import inspect_calls
from scripts.value.positive_study import marks
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import fresh


def grade(items: list[Row], plan: Row, calls: list[Row], truth: Row) -> Row:
    stamps = {item["id"]: hash_value(answers.render(item, "B")) for item in items}
    check(stamps == plan["prompts"] and len(stamps) == len(items)
          and stamps.keys() == truth.keys(), "Prompt substitution")
    refs = {key: value["references"] for key, value in truth.items()}
    requests = projection_inputs.schedule(items, set(plan["reused"]))
    rows = [{**answers.mark(req, call, refs), "passages": 5}
            for req, call in zip(requests, calls, strict=True)]
    return {
        "study": hash_value(plan), "reader": answers.META, "rows": rows,
        "grades": {key: marks(info) for key, info in truth.items() if info["options"]},
    }


def verify(folder: Path, items: list[Row], plan: Row, inputs: Path) -> Row:
    truth = answers.verified(inputs / "references.json", plan["references"])
    calls = [json.loads(r) for r in (folder / "calls.jsonl").read_bytes().splitlines()]
    result = grade(items, plan, calls, truth)
    requests = projection_inputs.schedule(items, set(plan["reused"]))
    refs = {k: v["references"] for k, v in truth.items()}
    count = inspect_calls(requests, calls, result["rows"], refs)
    check(count == 900 and len(result["grades"]) == 353, "Wrong capture size")
    return result


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    plan = json.loads((RESULTS / "projection-inputs.json").read_bytes())
    items = answers.verified(args.inputs / "questions.json", plan["inputs"])
    if args.verify_run:
        archived = json.loads((RESULTS / "projection.json").read_bytes())
        check(archived == verify(args.verify_run, items, plan, args.inputs), "Different capture")
        print("900 reader calls verified")
    else:
        if not args.out:
            cli.error("--out is required for a new run")
        folder = fresh(args.out)
        print("Projection reader", folder.name, flush=True)
        requests = projection_inputs.schedule(items, set(plan["reused"]))
        with recipient(args.runtime, args.weights, folder) as client, (
            (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n")
        ) as stream:
            answers.record(requests, lambda p: answers.complete(client, p), stream)
        save(folder / "projection.json", verify(folder, items, plan, args.inputs))


if __name__ == "__main__":
    main()
