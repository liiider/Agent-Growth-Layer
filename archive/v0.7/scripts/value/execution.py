"""Complete the original fixed answers and compare the same three examples on each policy."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path

from benchmark.measure import Recorder
from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, answers, local_answers, strong
from scripts.value import execution_methods as methods
from scripts.value import execution_score as score
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs


def read(name: str) -> Row:
    return json.loads((RESULTS / (name + ".json")).read_bytes())


def baseline(items: list[Row]) -> Iterator[answers.Request]:
    for item in items:
        yield (item["id"], "S"), answers.render(item, "S")


def check_items(items: list[Row], tasks: list[Row]) -> None:
    check(len(items) == len(tasks) == len({q["id"] for q in items}), "Wrong number of tasks")
    for item, task in zip(items, tasks, strict=True):
        check(item["id"] == task["id"] and len(item["passages"]["S"]) == 5
              and hash_value(answers.render(item, "S")) == task["prompt"], "Different baseline")


def tail() -> list[Row]:
    cases = read("probe-inputs")["sources"][WIKI]
    return sorted(cases, key=lambda q: q["id"])[600:]


def prepare(root: Path, output: Path) -> None:
    print("Preparing", output.name, flush=True)
    ref = json.loads(BASELINE.read_bytes())["datasets"][WIKI]
    entries = load_inputs(root, WIKI, ref)
    fixed = read("ranking")["summary"][WIKI]["selection"]
    selected = [{"R": [], "P": [], "T": []} for _ in entries]
    items, refs, _ = answer_sources.prepare(
        root, WIKI, entries, selected, fixed, offset=600, count=400,
    )
    check_items(items, tail())
    save(output / "items.json", items)
    save(output / "references.json", refs)
    live, questions = score.rollout(read, folder=output)
    save(output / "live.json", live)
    seal = {"items": hash_value(items), "references": hash_value(refs), "live": hash_value(live)}
    save(output / "seal.json", seal)
    print("Inputs", len(items), "choices", len(questions) * 4, "seal", hash_value(seal))


def load(inputs: Path) -> tuple[list[Row], list[methods.Question], Row, Row]:
    lock = json.loads((inputs / "seal.json").read_bytes())
    items = answers.verified(inputs / "items.json", lock["items"])
    check_items(items, tail())
    raw = answers.verified(inputs / "live.json", lock["live"])
    live, questions = score.rollout(read, saved=raw)
    return items, questions, live, lock


def grade(items: list[Row], refs: Row, records: list[Row]) -> list[Row]:
    check({r["id"] for r in items} == refs.keys(), "Incomplete references")
    graded = [{**answers.mark(req, row, refs), "passages": 5}
              for req, row in zip(baseline(items), records, strict=True)]
    local_answers.inspect_calls(baseline(items), records, graded, refs)
    return graded


def _read_lines(path: Path) -> list[Row]:
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def finish(inputs: Path, folder: Path, *, verify: bool) -> None:
    items, _, current, seal = load(inputs)
    refs = answers.verified(inputs / "references.json", seal["references"])
    data: Row = {
        "meta": score.META, "deployment": current, "choices": _read_lines(folder / "choices.jsonl"),
        "answers": grade(items, refs, _read_lines(folder / "calls.jsonl")), "summary": {},
    }
    data["summary"] = score.replay(data, read)
    if verify:
        check(data == read("execution"), "Changed observations or scores")
    else:
        save(folder / "execution.json", data)
    print("Calls", data["summary"]["calls"], "seal", hash_value(seal))


def generate(inputs: Path, runtime: Path, weights: Path, folder: Path) -> None:
    print("Execution", folder.name, flush=True)
    items, questions, _, lock = load(inputs)
    print("Seal", hash_value(lock), flush=True)
    with (
        strong.recipient(runtime, weights, folder) as client,
        (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n") as stream,
        (folder / "choices.jsonl").open("x", encoding="utf8", newline="\n") as journal,
    ):
        answers.record(baseline(items), lambda p: answers.complete(client, p), stream)
        decide = Recorder(client, journal)
        for i, (_, _, _, prompt) in enumerate(methods.requests(questions), 1):
            decide(prompt, methods.CODES)
            if i % 200 == 0:
                print("choices", i, flush=True)
    finish(inputs, folder, verify=False)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    if args.prepare and args.out:
        prepare(args.root, fresh(args.out))
    elif args.weights and args.inputs and args.out:
        generate(args.inputs, args.runtime, args.weights, fresh(args.out))
    elif args.verify_run and args.inputs:
        finish(args.inputs, args.verify_run, verify=True)
    else:
        cli.error("Specify --out for preparation, --inputs and --out for generation or verify.")


if __name__ == "__main__":
    main()
