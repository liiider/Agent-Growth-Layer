"""Rebuild the original fits and lock the second short-answer sample before inference."""

import argparse
import json
from pathlib import Path

from benchmark.datasets import FILES
from benchmark.protocol import check, hash_value
from scripts.value.adaptive import assess
from scripts.value.answer_sources import SAMPLE_SIZE, prepare
from scripts.value.budgets import link
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.robustness import reproduce
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs


def _log(
    entries: list[Entry], source: Row, plans: list[Row],
    scores: dict[tuple[int, int], dict[int, int]],
) -> list[Row]:
    data = []
    for held in range(FOLDS):
        _, _, validation, _ = crossfit(held)
        predicted = []
        for i, item in enumerate(entries):
            if item.fold in (held, validation):
                values = scores[held, i]
                ref = item.pool.order[plans[held]["fixed"]][:5]
                # learn emitted this dictionary in decreasing score order, with stable ties.
                predicted.append({"T": list(values.values())[:5], "S": [values[j] for j in ref]})
        data.append({"model": source["models"][held * 2 + 1]["artifact"], "scores": predicted})
    return data


def capture(root: Path, folder: Path, original: Row, name: str) -> Row:
    source = original["studies"][name]
    plans = original["summary"][name]["selection"]
    entries = load_inputs(root, name, json.loads(BASELINE.read_bytes())["datasets"][name])
    scores = {}
    ranks = reproduce(entries, source, scores=scores)
    data = _log(entries, source, plans, scores)
    items, refs, _ = prepare(root, name, entries, ranks, plans, offset=SAMPLE_SIZE)
    links = link(root, name, original, offset=SAMPLE_SIZE)
    check([r["id"] for r in links] == [r["id"] for r in items], "Unpaired sample")
    save(folder / f"{name}-inputs.json", items)
    save(folder / f"{name}-references.json", refs)
    return {"folds": data, "links": links, "inputs": hash_value(items),
            "references": hash_value(refs)}


def replay(bundle: Row, original: Row) -> Row:
    prior = json.loads((RESULTS / "budgets.json").read_bytes())
    check(bundle["protocol"] == "dynamic-context-1" and set(bundle["studies"]) == set(FILES)
          and hash_value(original) == bundle["ranking"] == prior["ranking"], "Different sources")
    summary = {}
    for name, study in bundle["studies"].items():
        source = original["studies"][name]
        plans = original["summary"][name]["selection"]
        result, choices = assess(name, source, plans, study["folds"])
        old = prior["link"][name]
        ids = [v["id"] for v in study["links"]]
        indices = [v["index"] for v in study["links"]]
        check(ids == sorted(set(ids)) and len(ids) == len(set(indices)) == SAMPLE_SIZE
              and not set(indices).intersection(v["index"] for v in old)
              and ids[0] > old[-1]["id"]
              and all(type(i) is int and 0 <= i < len(choices) for i in indices),
              "Repeated or out-of-order sample")
        summary[name] = {**result, "sample": [choices[i] for i in indices]}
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
        bundle = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        studies = {}
        for name in FILES:
            studies[name] = capture(args.root, folder, original, name)
            print(name, "models and second sample verified", flush=True)
        bundle = {"protocol": "dynamic-context-1", "ranking": hash_value(original),
                  "studies": studies}
        bundle["summary"] = replay(bundle, original)
        save(folder / "adaptive.json", bundle)
    result = replay(bundle, original)
    check(bundle["summary"] == result, "Different calibration")
    for name, row in result.items():
        print(name, row["using_team"], row["arms"]["D"], row["vs"]["B"],
              row["preserved"], {k: sum(x[k] for x in row["sample"]) for k in "BHD"})


if __name__ == "__main__":
    main()
