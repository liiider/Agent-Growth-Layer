"""Prepare a frozen span-selection trial on already ranked public passages."""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import FILES, SAG, batches
from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, answers
from scripts.value import context_sources as official
from scripts.value import context_units as units
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry, learn
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.team import elapsed, fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

PROTOCOL = "context-read-1"
OFFSETS = {"2wikimultihopqa": 800, "musique": 300}
SIZE = 100
Signals = tuple[dict[int, int], dict[int, int]]
Outcomes = dict[str, tuple[list[str], frozenset[int]]]


@dataclass(frozen=True)
class Input:
    key: str
    index: int
    fold: int
    question: str
    frame: units.Frame
    local: list[str]


def choose(name: str, keys: list[str], excluded: set[str]) -> list[str]:
    check(name in FILES and len(keys) == len(set(keys)), "Invalid source or keys")
    remaining = sorted(keys)[OFFSETS.get(name, 200):]
    picked = [k for k in remaining if k not in excluded][:SIZE]
    check(len(picked) == SIZE, "Not enough questions")
    return picked


def arms(name: str) -> str:
    return "BP" + units.CUTS + ("S" if name in SAG else "")


def fit(
    held: int, train: list[Input], targets: list[Input], observations: Outcomes,
) -> tuple[list[Signals], Row]:
    _, prior, _, _ = crossfit(held)
    keys = [v.key for v in train]
    check(observations.keys() == set(keys) and all(v.fold in prior for v in train)
          and all(v.fold == held for v in targets)
          and len(set(keys + [t.key for t in targets])) == len(train) + len(targets),
          "Only historical outcomes allowed")
    spans, docs = [], []
    for v in train:
        aliases, matched = observations[v.key]
        spans.append(Entry(v.frame.fragments, units.labels(v.frame, aliases), v.fold))
        docs.append(Entry(v.frame.documents, matched, v.fold))
    answer_scores, source_scores = [], []
    _, a = learn(spans, [r.frame.fragments for r in targets], scores_out=answer_scores)
    _, b = learn(docs, [r.frame.documents for r in targets], scores_out=source_scores)
    return list(zip(answer_scores, source_scores, strict=True)), {
        "n": len(keys), "history": hash_value(keys),
        "zero": sum(not s.gold for s in spans), "answers": a, "evidence": b,
    }


def build(task: Input, signals: Signals) -> tuple[Row, Row]:
    frame = task.frame
    passages = {"B": frame.texts, "P": frame.texts[:2]}
    if task.local:
        passages["S"] = task.local
    cuts = {}
    for arm in units.CUTS:
        start = perf_counter_ns()
        plan = units.select(frame, units.score(frame, arm, *signals))
        cost = elapsed(start)
        passages[arm] = plan.passages
        cuts[arm] = {
            "indices": list(plan.indices), "fallback": plan.fallback,
            "bytes": plan.size, "elapsed_us": cost,
        }
    item = {"id": task.key, "question": task.question, "passages": passages}
    audit = {
        "id": task.key, "fold": task.fold, "index": task.index, "cut": cuts,
        "docs": [u.doc for u in frame.pieces],
        "budget": units.size(frame.texts) * units.PERCENT // 100,
        "bytes": {k: units.size(v) for k, v in passages.items()},
        "prompts": {k: hash_value(answers.render(item, k)) for k in passages},
        "lengths": {k: len(v) for k, v in passages.items()},
        "scores": [[s[i] for i in range(len(s))] for s in signals],
    }
    return item, audit


def verify_item(name: str, row: Row, item: Row | None = None) -> None:
    keys = set(arms(name))
    check(keys == row["prompts"].keys() == row["lengths"].keys() == row["bytes"].keys()
          and row["cut"].keys() == set(units.CUTS)
          and row["budget"] == units.PERCENT * row["bytes"]["B"] // 100,
          "Unpaired context sources")
    docs = row["docs"]
    count = row["lengths"]["B"]
    check(0 < count <= 5 and docs == sorted(docs) and set(docs) == set(range(count))
          and row["lengths"]["P"] == min(count, 2), "Changed segment layout")
    for k, cut in row["cut"].items():
        indices = cut["indices"]
        check(bool(indices) and sorted(set(indices)) == indices and 0 <= indices[0]
              and indices[-1] < len(docs) and type(cut["fallback"]) is bool
              and len({docs[i] for i in indices}) == row["lengths"][k]
              and row["bytes"][k] == cut["bytes"] and cut["elapsed_us"] >= 0
              and (cut["fallback"] or cut["bytes"] <= row["budget"]), "Invalid extract")
    spans, evidence = row["scores"]
    check(len(spans) == len(docs) and len(evidence) == count
          and all(type(x) is int and 0 <= x <= 1000 for x in spans + evidence), "Invalid scores")
    if item is not None:
        passages = item["passages"]
        check(item["id"] == row["id"] and keys == passages.keys()
              and passages["P"] == passages["B"][:2], "Different input")
        frame = units.extract(item["question"], passages["B"], name in SAG)
        check(docs == [u.doc for u in frame.pieces], "Different units")
        signals: Signals = (dict(enumerate(spans)), dict(enumerate(evidence)))
        restored, audit = build(Input(
            row["id"], row["index"], row["fold"], item["question"], frame, passages.get("S", []),
        ), signals)
        for k in units.CUTS:
            audit["cut"][k]["elapsed_us"] = row["cut"][k]["elapsed_us"]
        check(restored == item and audit == row, "Different excerpt or prompt")


def _selector(name: str) -> set[str]:
    if name != "locomo":
        return set()
    timed = json.loads((RESULTS / "time.json").read_bytes())["studies"][name]["links"]
    return {v["id"] for v in timed}


def _source(
    root: Path, name: str, method: str, entries: list[Entry],
    orders: dict[str, tuple[str, ...]], targets: set[str],
) -> tuple[list[Input], dict[str, frozenset[int]]]:
    inputs: list[Input] = []
    observed = {}
    for docs, cases in batches(root, name):
        for case in cases:
            if case.skip:
                continue
            key = answer_sources.identity(name, case.id)
            index = len(inputs)
            current = entries[index]
            check(current.gold == case.gold, "Different source alignment")
            fixed = [docs[j] for j in current.pool.order[method][:5]]
            original = list(orders[case.id][:5]) if name in SAG else fixed
            positive = {docs[j] for j in current.gold}
            observed[key] = frozenset(i for i, doc in enumerate(original) if doc in positive)
            texts = [answer_sources.excerpt(case.question, doc, article=name in SAG)[0]
                     for doc in original]
            local = [answer_sources.excerpt(case.question, doc, article=True)[0]
                     for doc in fixed] if name in SAG and key in targets else []
            frame = units.extract(case.question, texts, article=name in SAG)
            inputs.append(Input(key, index, current.fold, case.question, frame, local))
    check(len(inputs) == len(observed) == len(entries), "Missing candidate")
    return inputs, observed


def selection(name: str, original: Row) -> tuple[list[str], list[int], list[str]]:
    check(name in FILES, "Unknown source")
    records = json.loads((RESULTS / f"{name}-reading.json").read_bytes())
    keys = records["keys"]
    folds = [r["fold"] for r in original["studies"][name]["rows"]]
    check(len(keys) == len(folds) and records["source"] == hash_value(original["studies"][name]),
          "Changed ordering")
    return keys, folds, choose(name, keys, _selector(name))


def prepare(
    name: str, root: Path, sag: Path, output: Path, original: Row, *, download: bool = False,
) -> Row:
    keys, folds, chosen = selection(name, original)
    reference = json.loads(BASELINE.read_bytes())["datasets"][name]
    t = perf_counter_ns()
    entries = load_inputs(root, name, reference)
    costs: Row = {"retrieval_us": elapsed(t), "frames_us": {}}
    check([v.fold for v in entries] == folds, "Changed fold")
    orders, report = {}, {}
    if name in SAG:
        ((docs, cases),) = batches(root, name)
        archive = official.load(sag, name, download=download)
        orders, report = official.align(docs, cases, archive)
        official.validate(name, report)
    refs = {answer_sources.identity(name, k): v
            for k, v in answer_sources._answers(name, root).items()}
    methods = [p["fixed"] for p in original["summary"][name]["selection"]]
    samples, lines, training, truth = {}, {}, {}, {}
    for method in sorted(set(methods)):
        t = perf_counter_ns()
        tasks, support = _source(root, name, method, entries, orders, set(chosen))
        costs["frames_us"][method] = elapsed(t)
        check([v.key for v in tasks] == keys, "Changed training sample")
        for held, fixed in enumerate(methods):
            if method != fixed:
                continue
            _, prior, _, _ = crossfit(held)
            train = [v for v in tasks if v.fold in prior]
            current = [v for v in tasks if v.fold == held and v.key in chosen]
            check(bool(current), "No recipients")
            outcomes = {v.key: (refs[v.key], support[v.key]) for v in train}
            estimates, audit = fit(held, train, current, outcomes)
            training[str(held)] = audit
            for task, prediction in zip(current, estimates, strict=True):
                k = task.key
                item, line = build(task, prediction)
                verify_item(name, line, item)
                samples[k], lines[k] = item, line
                truth[k] = {"references": refs[k], "positive": sorted(support[k]),
                            "needed": len(entries[task.index].gold)}
    items = [samples[k] for k in chosen]
    save(output / f"{name}-inputs.json", items)
    save(output / f"{name}-references.json", truth)
    return {
        "rows": [lines[k] for k in chosen], "training": training,
        "inputs": hash_value(items), "references": hash_value(truth),
        "official": report, "costs": costs,
    }


def validate(name: str, study: Row, original: Row) -> None:
    keys, folds, chosen = selection(name, original)
    if name in SAG:
        official.validate(name, study["official"])
    check([r["id"] for r in study["rows"]] == chosen, "Question substitution")
    for row in study["rows"]:
        i = row["index"]
        check(0 <= i < len(keys) and keys[i] == row["id"] and folds[i] == row["fold"],
              "Wrong fold linkage")
        verify_item(name, row)
    for held in range(FOLDS):
        _, past, _, _ = crossfit(held)
        audit = study["training"][str(held)]
        train = [k for k, f in zip(keys, folds, strict=True) if f in past]
        check(hash_value(train) == audit["history"] and len(train) == audit["n"]
              and 0 <= audit["zero"] <= len(train), "Wrong teaching history")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--sag", type=Path, required=True)
    cli.add_argument("--download", action="store_true")
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Prepared location", folder.name, flush=True)
    ranking = baseline()
    studies = {}
    for name in FILES:
        print("Preparing", name, flush=True)
        studies[name] = prepare(name, args.root, args.sag, folder, ranking, download=args.download)
        validate(name, studies[name], ranking)
    save(folder / "context-read.json", {
        "protocol": PROTOCOL, "ranking": hash_value(ranking),
        "official": official.COMMIT, "studies": studies,
    })


if __name__ == "__main__":
    main()
