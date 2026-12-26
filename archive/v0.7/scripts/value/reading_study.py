"""Fit reading proposals independently of the final answer review for each held fold."""

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, SAG, batches
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answer_sources, field_fit, field_spans
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry
from scripts.value.robust_study import baseline, save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

PROTOCOL = "public-value-reading-1"


def candidates(
    root: Path, name: str, entries: list[Entry], order: str,
) -> list[field_fit.Sample]:
    samples = []
    for docs, cases in batches(root, name):
        for case in cases:
            if case.skip:
                continue
            current = entries[len(samples)]
            passages = [answer_sources.excerpt(case.question, docs[j], article=name in SAG)[0]
                        for j in current.pool.order[order][:5]]
            key = answer_sources.identity(name, case.id)
            samples.append(field_fit.sample(key, current.fold, case.question, passages))
    check(len(entries) == len(samples) == len({r.key for r in samples}), "Incomplete reading set")
    return samples


def grade(output: Row, raw: Row, references: field_fit.Refs) -> Row:
    check(references.keys() == raw.keys() == output["samples"].keys(), "Unknown task")
    rows = {}
    for key, fields in raw.items():
        picks = output["samples"][key]
        check(fields.keys() == {"expert", *field_fit.METHODS}, "Wrong methods")
        scores = {}
        for method, tokens in fields.items():
            mark = answer_scoring.evaluate(" ".join(tokens), references[key]) if tokens else None
            fixed = picks["expert"] if method == "expert" else picks[method]["value"]
            check(fixed == (mark["prediction_sha256"] if mark else None), "Changed answer")
            scores[method] = mark
        rows[key] = scores
    return {"lock": hash_value(output), "scores": rows}


def train(root: Path, name: str, ranking: Row, folder: Path) -> None:
    print("Preparing", name, flush=True)
    reference = json.loads(BASELINE.read_bytes())["datasets"][name]
    start = perf_counter_ns()
    entries = load_inputs(root, name, reference)
    original = ranking["studies"][name]
    check([q.fold for q in entries] == [r["fold"] for r in original["rows"]], "Changed folds")
    schedules = ranking["summary"][name]["selection"]
    costs: Row = {"retrieval_us": elapsed(start), "extract_us": {}}
    choices, local, audits = {}, {}, {}
    references = {}
    tasks: list[field_fit.Sample] = []
    for method in sorted({r["fixed"] for r in schedules}):
        start = perf_counter_ns()
        tasks = candidates(root, name, entries, method)
        costs["extract_us"][method] = elapsed(start)
        if not references:
            keys = {r.key for r in tasks}
            available = answer_sources._answers(name, root)
            references = {answer_sources.identity(name, k): v for k, v in available.items()
                          if answer_sources.identity(name, k) in keys}
            check(references.keys() == keys, "Incomplete source answers")
        for held in range(FOLDS):
            if schedules[held]["fixed"] != method:
                continue
            _, train_folds, valid, _ = crossfit(held)
            history = {r.key: references[r.key] for r in tasks if r.fold in train_folds}
            calibrate = {r.key: references[r.key] for r in tasks if r.fold == valid}
            audit, outputs, full = field_fit.run(tasks, history, calibrate, held)
            check(not choices.keys() & outputs.keys(), "Repeated prediction")
            audits[str(held)] = audit
            choices.update(outputs)
            local.update(full)
            print(name, held, len(outputs), flush=True)
    result = {
        "protocol": PROTOCOL, "name": name, "cap": field_spans.CAP, "source": hash_value(original),
        "keys": [q.key for q in tasks], "samples": choices, "audit": audits, "costs": costs,
    }
    save(folder / f"{name}-reading.json", result)
    save(folder / f"{name}-local.json", local)
    pinned = json.loads((folder / f"{name}-reading.json").read_bytes())
    save(folder / f"{name}-marks.json", grade(pinned, local, references))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--source", choices=FILES, nargs="+")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Selections", folder.name, flush=True)
    original = baseline()
    for name in args.source or FILES:
        train(args.root, name, original, folder)


if __name__ == "__main__":
    main()
