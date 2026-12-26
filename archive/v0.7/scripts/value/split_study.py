"""Reassign the same 2Wiki requests with and without shared supporting titles."""

import argparse
import json
import re
from dataclasses import replace
from pathlib import Path

from agent_growth import GrowthEngine

from benchmark.datasets import batches
from benchmark.protocol import check, hash_value
from scripts.value import evidence, review_audit, review_study, sparse
from scripts.value.answer_sources import _title
from scripts.value.candidates import FIXED
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit, score_rows
from scripts.value.ranking import Entry, Fit, _ranks, learn
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.robustness import title_folds
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

NAME = "2wikimultihopqa"
METHODS = ("questions", "titles")
SEEDS = range(5)
KEYS = {f"{mode}-{seed}": (mode, seed) for mode in METHODS for seed in SEEDS}
PROTOCOL = "review-split-v1"


def linkage(root: Path, entries: list[Entry]) -> list[list[int]]:
    questions: dict[tuple[str, ...], int] = {}
    titles: dict[str, int] = {}
    links = []
    for docs, cases in batches(root, NAME):
        for case in cases:
            if case.skip:
                continue
            check(entries[len(links)].gold == case.gold, "Different source order")
            words = tuple(re.findall(r"[^\W_]+", case.question.lower()))
            headings = {_title(docs[i]) for i in case.gold}
            check(bool(words) and "" not in headings, "Missing question or title")
            codes = [titles.setdefault(t, len(titles)) for t in sorted(headings)]
            links.append([questions.setdefault(words, len(questions)), *sorted(codes)])
    check(len(links) == len(entries), "Incomplete grouping")
    return links


def _split(links: list[list[int]], mode: str, seed: int) -> tuple[list[int], Row]:
    order = sorted(range(len(links)), key=lambda i: hash_value([PROTOCOL, seed, i]))
    tags = []
    for i in order:
        question, *headings = links[i]
        group = {f"q{question}"}
        if mode == "titles":
            group.update(f"t{key}" for key in headings)
        tags.append(group)
    labels, sizes = title_folds(tags)
    folds = [-1] * len(links)
    for i, held in zip(order, labels, strict=True):
        folds[i] = held
    shared = 0
    for held in range(FOLDS):
        workers = crossfit(held)[1]
        observed = {t for i, v in enumerate(links) if folds[i] in workers for t in v[1:]}
        shared += sum(not observed.isdisjoint(v[1:]) for i, v in enumerate(links)
                      if folds[i] == held)
    check(mode == "questions" or not shared, "Supporting title shared across workers")
    return folds, {**sizes, "overlap": shared, "assignment": hash_value(folds)}


def partition(
    rows: list[Row], links: list[list[int]], mode: str, seed: int,
) -> tuple[list[Row], list[Row], Row]:
    check(mode in METHODS and type(seed) is int and seed in SEEDS, "Unknown grouping")
    for row, link in zip(rows, links, strict=True):
        check(2 <= len(link) <= 1 + row["needed"] and all(type(n) is int and n >= 0 for n in link)
              and link[1:] == sorted(set(link[1:])), "Invalid question or title links")
    folds, sizes = _split(links, mode, seed)
    # Discard all prior fitted scores and calibration decisions.
    records = [{"fold": held, "available": r["available"], "needed": r["needed"],
                "positions": {k: r["positions"][k] for k in FIXED}}
               for held, r in zip(folds, rows, strict=True)]
    plans = []
    for held in range(FOLDS):
        valid = [r for r in records if r["fold"] == crossfit(held)[2]]
        plans.append({"fixed": evidence._best({k: score_rows(valid, k) for k in FIXED})})
    return records, plans, {**sizes, "fixed": [p["fixed"] for p in plans]}


def reference(
    entries: list[Entry], plans: list[Row], *, fit: Fit = learn,
) -> list[list[int]]:
    ranks: list[list[int]] = [[] for _ in entries]
    for held in range(FOLDS):
        workers = crossfit(held)[1]
        past = [row for row in entries if row.fold in workers]
        training = sparse.samples(past, plans[held]["fixed"])["displayed"]
        indices = [i for i, row in enumerate(entries) if row.fold == held]
        outputs, _ = fit(training, [entries[i].pool for i in indices])
        for i, result in zip(indices, outputs, strict=True):
            ranks[i] = _ranks(entries[i], result)
    return ranks


def measure(rows: list[Row], plans: list[Row], trial: Row) -> Row:
    seen = [r["visible"] for r in trial["positions"]]
    check(trial["reference"] == hash_value(seen), "Changed independent display baseline")
    counts = []
    for held, plan in enumerate(plans):
        workers = crossfit(held)[1]
        total = sum(any(p <= 5 for p in r["positions"][plan["fixed"]])
                    for r in rows if r["fold"] in workers)
        counts.append({"count": total})
    prior = {"positions": [{"visible": r} for r in seen], "log": counts}
    stats = review_audit.measure(rows, plans, prior, trial)
    primary = stats["arms"]["shown"]
    return {**stats, "exposure": review_audit.exposure(rows, trial, "shown"),
            "double_harm": primary["gained"] - 2 * primary["lost"]}


def stability(trials: Row) -> Row:
    check(trials.keys() == KEYS.keys(), "Incomplete reassignment series")
    passed = {k: sum(trials[f"{k}-{s}"]["signal"] for s in SEEDS) for k in METHODS}
    grouped = [trials[f"titles-{s}"]["arms"]["shown"] for s in SEEDS]
    return {**passed, "stable": min(passed.values()) >= 4
            and all(r["gained"] >= r["lost"] for r in grouped)}


def replay(data: Row, original: Row, control: Row) -> Row:
    check(data["protocol"] == PROTOCOL and data["source"] == NAME
          and data["ranking"] == control["ranking"] == hash_value(original)
          and data["runs"].keys() == KEYS.keys(), "Wrong source or assignment series")
    links = data["links"]
    rows = original["studies"][NAME]["rows"]
    reports, seen = {}, set()
    for key, (mode, seed) in KEYS.items():
        records, plans, design = partition(rows, links, mode, seed)
        run = data["runs"][key]
        check(design == run["design"], "Grouping or calibration changed")
        results = measure(records, plans, run)
        for item in run["log"]:
            for proof in item["proofs"]:
                check(proof["event"] not in seen, "Repeated simulated review")
                seen.add(proof["event"])
        reports[key] = {**results, "design": design}
    _, groups = title_folds([{str(i) for i in keys[1:]} for keys in links])
    check(groups == control["studies"][NAME]["titles"], "Different original title components")
    return {"trials": reports, "verified": len(seen), **stability(reports)}


def capture(root: Path, folder: Path, original: Row) -> Row:
    print("Capture", folder.name, flush=True)
    entries = load_inputs(root, NAME, json.loads(BASELINE.read_bytes())["datasets"][NAME])
    links = linkage(root, entries)
    rows = original["studies"][NAME]["rows"]
    runs = {}
    for key, (mode, seed) in KEYS.items():
        records, plans, design = partition(rows, links, mode, seed)
        assigned = [replace(entry, fold=r["fold"])
                    for entry, r in zip(entries, records, strict=True)]
        check(all(len(e.gold) == row["needed"] for e, row in zip(assigned, records, strict=True)),
              "Different evidence requirements")
        control = reference(assigned, plans)
        run = review_study.capture(NAME, assigned, plans, GrowthEngine(folder / f"{key}.db"))
        runs[key] = {**run, "design": design, "reference": hash_value(control)}
        measure(records, plans, runs[key])
        save(folder / f"{key}.json", runs[key])
        print(key, "complete", flush=True)
    return {"protocol": PROTOCOL, "source": NAME, "ranking": hash_value(original),
            "links": links, "runs": runs}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    original = baseline()
    control = json.loads((RESULTS / "robustness.json").read_bytes())
    if args.replay:
        data = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        data = capture(args.root, folder, original)
        data["summary"] = replay(data, original, control)
        save(folder / "splits.json", data)
    summary = replay(data, original, control)
    check(summary == data["summary"], "Different sensitivity summary")
    print({k: v for k, v in summary.items() if k != "trials"})


if __name__ == "__main__":
    main()
