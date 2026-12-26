"""Fresh answer comparison of the finite review budget with its best fixed queue."""

import argparse
import json
from pathlib import Path

from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers, effect, queue_study
from scripts.value.decisions import Row
from scripts.value.queue_study import COUNT, NAME
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import fresh

META = {"protocol": "queue-answers-1", "order": effect.META["protocol"],
        "generation": answers.META, "arms": {"S": "gap", "V": "visible", "M": "shown"}}


def qualify(result: Row) -> bool:
    scores = result["arms"]
    return (effect.qualify(scores) and scores["M"]["em"] + 1e-12 >= scores["S"]["em"] + 0.02
            and all(result["impact"][k]["double_harm"] >= 0 for k in "SV"))


def replay(trial: Row, study: Row) -> Row:
    check(trial["source"] == NAME and trial["meta"] == META and trial["study"] == hash_value(study)
          and len(study["summary"][NAME]) == COUNT, "Changed review comparison")
    summary = effect.summary(trial["rows"], study["summary"][NAME])
    return {**summary, "signal": qualify(summary)}


def run(inputs: Path, runtime: Path, weights: Path, out: Path, study: Row) -> None:
    lock = study["studies"][NAME]
    items = answers.verified(inputs / f"{NAME}-inputs.json", lock["inputs"])
    folder = fresh(out / NAME)
    print("Review", NAME, folder.name, flush=True)
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        answers.record(effect.schedule(items), lambda p: answers.complete(client, p), stream)
    refs = answers.verified(inputs / f"{NAME}-references.json", lock["references"])
    with journal.open(encoding="utf8") as trace:
        calls = [json.loads(line) for line in trace]
    data = {"source": NAME, "meta": META, "study": hash_value(study),
            "rows": effect.grade(items, refs, calls)}
    data["summary"] = replay(data, study)
    save(folder / f"{NAME}-queue.json", data)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", choices=(NAME,), default=NAME)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--replay", type=Path)
    args = cli.parse_args()
    study = json.loads((RESULTS / "queue.json").read_bytes())
    check(queue_study.replay(study, *queue_study.inputs()) == study["summary"],
          "Different releases or question subset")
    if args.replay:
        data = json.loads(args.replay.read_bytes())
        result = replay(data, study)
        check(result == data["summary"], "Different limited review score")
        print(canonical(result))
    else:
        if not args.inputs or not args.out:
            cli.error("Choose input and output folders")
        run(args.inputs, args.runtime, args.weights, args.out, study)
        print(NAME, "complete", flush=True)


if __name__ == "__main__":
    main()
