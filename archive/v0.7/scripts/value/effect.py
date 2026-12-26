"""Paired final answers on evidence selected from matched historical feedback."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path

from benchmark.protocol import canonical, check, hash_value
from scripts.value import answers, effect_study, impact
from scripts.value.answer_scoring import paired_changes, summarize, verify
from scripts.value.answers import Request
from scripts.value.decisions import Row
from scripts.value.effect_study import SIZES
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import fresh

META = {"protocol": "paired-effect-1", "generation": answers.META}
ARMS = "SVM"


def _order(key: str) -> list[str]:
    return sorted(ARMS, key=lambda arm: hash_value([META["protocol"], key, arm]))


def schedule(items: list[Row]) -> Iterator[Request]:
    for item in items:
        for arm in _order(item["id"]):
            check(0 < len(item["passages"][arm]) <= 5, "Unexpected evidence length")
            yield (item["id"], arm), answers.render(item, arm)


def grade(items: list[Row], refs: dict[str, list[str]], calls: list[Row]) -> list[Row]:
    index = {item["id"]: item for item in items}
    check(index.keys() == refs.keys() and len(index) == len(items), "Missing or duplicate item")
    graded = []
    for req, row in zip(schedule(items), calls, strict=True):
        (key, arm), _ = req
        item = index[key]
        graded.append({**answers.mark(req, row, refs), "clipped": item["clipped"][arm],
                       "passages": len(item["passages"][arm])})
    return graded


def qualify(arms: Row) -> bool:
    m, v, s = (arms[k] for k in "MVS")
    return (m["em"] + 1e-12 >= v["em"] + 0.03 and m["em"] >= s["em"]
            and m["f1"] >= max(v["f1"], s["f1"]))


def summary(graded: list[Row], cases: list[Row]) -> Row:
    check(len({row["id"] for row in cases}) == len(cases) > 0, "Duplicate or empty sample")
    expected = [(c["id"], arm) for c in cases for arm in _order(c["id"])]
    groups: dict[str, list[Row]] = {arm: [] for arm in ARMS}
    for item, (key, arm) in zip(graded, expected, strict=True):
        check(item["id"] == key and item["arm"] == arm and item["passages"] > 0, "Unpaired answer")
        verify(item)
        groups[arm].append(item)
    scores = {k: summarize(v) for k, v in groups.items()}
    coverage = {k: [row[k] for row in cases] for k in ARMS}
    return {
        "arms": scores, "n": len(cases), "calls": len(graded), "signal": qualify(scores),
        "covered": {k: sum(v) for k, v in coverage.items()},
        "vs": {k: paired_changes(groups[k], groups["M"]) for k in "SV"},
        "impact": {k: impact.compare(groups[k], groups["M"], coverage[k], coverage["M"])
                   for k in "SV"},
    }


def replay(result: Row, study: Row) -> Row:
    source = result["source"]
    check(source in SIZES and result["meta"] == META and result["study"] == hash_value(study)
          and len(study["summary"][source]) == SIZES[source], "Changed sample or model")
    return summary(result["rows"], study["summary"][source])


def run(name: str, inputs: Path, runtime: Path, weights: Path, out: Path, study: Row) -> None:
    lock = study["studies"][name]
    items = answers.verified(inputs / f"{name}-inputs.json", lock["inputs"])
    folder = fresh(out / name)
    print("Matched", name, folder.name, flush=True)
    journal = folder / "calls.jsonl"
    with recipient(runtime, weights, folder) as client, (
        journal.open("x", encoding="utf8", newline="\n")
    ) as stream:
        answers.record(schedule(items), lambda p: answers.complete(client, p), stream)
    refs = answers.verified(inputs / f"{name}-references.json", lock["references"])
    with journal.open(encoding="utf8") as trace:
        calls = [json.loads(line) for line in trace]
    payload = {"source": name, "meta": META, "study": hash_value(study),
               "rows": grade(items, refs, calls)}
    payload["summary"] = replay(payload, study)
    save(folder / f"{name}-effect.json", payload)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--source", choices=SIZES, nargs="+", default=list(SIZES))
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--replay", type=Path, nargs="+")
    args = cli.parse_args()
    study = json.loads((RESULTS / "effect.json").read_bytes())
    check(effect_study.replay(study, *effect_study.inputs()) == study["summary"],
          "Changed feedback trial")
    if args.replay:
        for path in args.replay:
            result = json.loads(path.read_bytes())
            scores = replay(result, study)
            check(scores == result["summary"], "Inconsistent matched grades")
            print(result["source"], canonical(scores))
    else:
        if not args.inputs or not args.out or len(set(args.source)) != len(args.source):
            cli.error("Choose inputs, output and distinct sources")
        for name in args.source:
            run(name, args.inputs, args.runtime, args.weights, args.out, study)
            print(name, "complete", flush=True)


if __name__ == "__main__":
    main()
