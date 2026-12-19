"""Freeze which cases to review before simulating any human outcome."""

import argparse
import json
from collections.abc import Callable
from pathlib import Path

from benchmark.datasets import batches
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answer_sources, fact_reader, probes
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.procedure_inputs import HOT, WIKI, prepare
from scripts.value.robust_study import RESULTS, baseline, save
from scripts.value.team import fresh
from scripts.value.transfer_evidence import BASELINE, load_inputs

SOURCES = (WIKI, HOT)
SEEDS = range(5)
LIMITS = (5, 10, 20)
PROTOCOL = "public-comparison-checks-1"
Reveal = Callable[[str], str]


def winner(grades: Row) -> str:
    check(grades.keys() == set(ops.SIDES), "Expected two alternatives")
    correct = [k for k, r in grades.items() if r["exact"]]
    return correct[0] if len(correct) == 1 else "neither"


def _strip(q: Row) -> Row:
    return {k: q[k] for k in ("id", "signs", "workflow", "role") if k in q}


def divide(raw: Row, held: int) -> tuple[list[Row], list[Row], list[Row]]:
    single, train, _, _ = crossfit(held)
    history = [_strip(q) for q in raw[WIKI] if q["fold"] in train]
    items = [_strip(q) for src in SOURCES for q in raw[src] if q["fold"] == held]
    smaller = [_strip(q) for q in raw[WIKI] if q["fold"] == single]
    check({r["id"] for r in history}.isdisjoint(q["id"] for q in items), "Mixed roles")
    return history, items, smaller


def order(history: list[Row], single: list[Row], seed: int) -> Row:
    selections = {m: probes.select(history, m, seed) for m in probes.METHODS}
    selections["single"] = probes.select(single, "weighted", seed)
    return selections


def recommend(history: list[Row], items: list[Row], picks: Row, reveal: Reveal) -> Row:
    guesses = {}
    for method in probes.METHODS:
        for n in LIMITS:
            reviews = probes.learn(history, picks[method][:n], reveal)
            guesses[f"{method}.{n}"] = probes.suggest(reviews, items)
    full = probes.learn(history, picks["random"], reveal)
    max_cover = probes.learn(history, picks["weighted"], reveal)
    active = max_cover[:20]
    single = probes.learn(history, picks["single"][:20], reveal)
    guesses["single"] = probes.suggest(single, items)
    guesses["own"] = probes.suggest(active, items, by_role=True)
    guesses["loose"] = ops._loose(active, items)
    guesses["full"] = probes.suggest(full, items)
    guesses["complete"] = probes.suggest(max_cover, items)
    for key, lessons in (("sdk", full), ("sdk20", active)):
        plans = ops._fit(lessons)
        guesses[key] = [ops._choose(plans, q) for q in items]
    return guesses


def freeze(raw: Row, reveal: Reveal) -> Row:
    sealed = {}
    for held in range(FOLDS):
        history, items, single = divide(raw, held)
        orders = {str(i): order(history, single, i) for i in SEEDS}
        sealed[str(held)] = {s: {"order": hash_value(selected),
                                 "choices": hash_value(recommend(history, items, selected, reveal))}
                             for s, selected in orders.items()}
    return sealed


def prepare_source(root: Path, name: str, ranking: Row) -> tuple[list[Row], Row]:
    ref = json.loads(BASELINE.read_bytes())["datasets"][name]
    entries = load_inputs(root, name, ref)
    selections = ranking["summary"][name]["selection"]
    items, corrections = [], {}
    for docs, cases in batches(root, name):
        for case in cases:
            if case.skip:
                continue
            key = answer_sources.identity(name, case.id)
            row = entries[len(items)]
            fixed = selections[row.fold]["fixed"]
            texts = [answer_sources.excerpt(case.question, docs[i], article=True)[0]
                     for i in row.pool.order[fixed][:5]]
            items.append({"id": key, "question": case.question, "passages": {"S": texts}})
            changes = fact_reader.alternatives(case.question, texts)
            if changes:
                corrections[key] = changes["repair"]
    rows, local, _ = prepare(items, "S")
    check(local.keys() == corrections.keys(), "Mismatched comparison")
    for q, e in zip(rows, entries, strict=True):
        q.update(corrections.get(q["id"], {}), fold=e.fold)
    return rows, local


def grades(root: Path, name: str, rows: list[Row], vault: Row) -> Row:
    refs = {answer_sources.identity(name, k): v
            for k, v in answer_sources._answers(name, root).items()}
    check(vault.keys() == {q["id"] for q in rows if "options" in q}, "Missing options")
    return {key: {k: answer_scoring.evaluate(text, refs[key]) for k, text in titles.items()}
            for key, titles in vault.items()}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Preparing", folder.name, flush=True)
    rows, local = {}, {}
    ranking = baseline()
    for name in SOURCES:
        rows[name], local[name] = prepare_source(args.root, name, ranking)
        data = json.loads((RESULTS / (name + "-reading.json")).read_bytes())
        check([r["id"] for r in rows[name]] == data["keys"] and all(
            data["samples"][q["id"]]["prompt"] == q["prompt"] for q in rows[name]
        ), "Unmatched input")
        print("Checked", name, flush=True)
    raw = {"version": PROTOCOL, "sources": rows}
    save(folder / "probe-inputs.json", raw)
    frozen = json.loads((folder / "probe-inputs.json").read_bytes())["sources"]
    first = grades(args.root, WIKI, frozen[WIKI], local[WIKI])
    lock = freeze(frozen, lambda k: winner(first[k]))
    payload = {"lock": hash_value(raw), "selections": lock}
    save(folder / "probe-orders.json", payload)
    other = grades(args.root, HOT, frozen[HOT], local[HOT])
    save(folder / "probe-grades.json", {"lock": hash_value(payload), WIKI: first, HOT: other})


if __name__ == "__main__":
    main()
