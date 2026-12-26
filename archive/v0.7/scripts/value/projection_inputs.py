"""Bind a read path to a historical problem shape. Generate all 1,000 base prompts."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from benchmark.datasets import batches, verify
from benchmark.protocol import check, hash_value
from scripts.value import answer_scoring, answer_sources, answers, compare_passages, context_sources
from scripts.value import projection as p
from scripts.value.context_units import size
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.positive_inputs import WIKI, winner
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.work_study import lookup

PROTOCOL = "projection-1"


def describe(item: Row, index: int, fold: int) -> tuple[Row, list[str]] | None:
    texts = item["passages"]["B"]
    headers = [d.partition("\n")[0] for d in texts]
    ticket = p.identify(item["question"], headers)
    if ticket is None:
        return None
    signs = {}
    views = {}
    for path in p.PATHS:
        data = p.read(ticket, headers, lambda i: texts[i].partition("\n")[2], path)
        signs.update(data.signs)
        views[path] = list(data.opened)
    manual = compare_passages.extract(item["question"], texts)
    check(manual is not None and manual.options == ticket.options, "Changed pair extraction")
    return {
        "id": item["id"], "index": index, "fold": fold, "workflow": ticket.workflow,
        "signs": signs, "open": views, "expert": manual.expert if manual else None,
        "bytes": size(texts), "heading": size(headers),
        "bodies": [len(d.encode()) - len(t.encode()) for t, d in zip(headers, texts, strict=True)],
        "options": [hash_value(answer_scoring.tokenize(v)) for v in ticket.options],
    }, list(ticket.options)


def instant(item: Row, records: list[Row], method: str) -> Row:
    """No target fields or labels are supplied. Log each accessed body."""
    start = perf_counter_ns()
    texts = item["passages"]["B"]
    headers = [doc.partition("\n")[0] for doc in texts]
    found = p.identify(item["question"], headers)
    if not found or method not in tuple(p.METHODS):
        raise ValueError("Unknown task or strategy")
    loaded: dict[int, str] = {}

    def body(i: int) -> str:
        if i not in loaded:
            loaded[i] = texts[i].partition("\n")[2]
        return loaded[i]

    field, decision = None, None
    if method == "A":
        pair = compare_passages.extract(item["question"], texts)
        decision = pair.expert if pair else None
        loaded.update({i: d.partition("\n")[2] for i, d in enumerate(texts)})
    elif method in "GPD":
        strategy = p.plan(records, found.workflow, classifier=method == "D")
        field = strategy.field
        if strategy.path:
            facts = p.read(found, headers, body, strategy.path)
            decision = p.decide(strategy, facts.signs)
    else:
        old = [(r["signs"], r["winner"]) for r in records if r["workflow"] == found.workflow]
        if old:
            signals = {}
            for key in p.PATHS:
                signals.update(p.read(found, headers, body, key).signs)
            decision = lookup(old, signals, "nearest" if method == "N" else "mirror")
    took = elapsed(start)
    return {
        "decision": decision, "policy": field, "elapsed_us": took,
        "opened": sorted(loaded),
        "bytes": size([doc if i in loaded else headers[i] for i, doc in enumerate(texts)]),
    }


def outcomes(held: int, cases: list[Row], truth: Row) -> dict[str, str]:
    _, prior, _, _ = crossfit(held)
    return {
        key: winner(truth[key]["options"], truth[key]["references"])
        for key in (q["id"] for q in cases if q["fold"] in prior)
    }


def resolve(cases: list[Row], items: Row, truth: Row) -> tuple[list[Row], Row]:
    entries, audits = {}, {}
    for held in range(FOLDS):
        observed = outcomes(held, cases, truth)
        prior = p.past(held, cases, observed)
        single = p.past(held, cases, observed, single=True)
        audits[str(held)] = {
            "history": hash_value(observed), "all": len(prior), "single": len(single),
        }
        for case in cases:
            if case["fold"] != held:
                continue
            key = case["id"]
            probes = {
                k: instant(items[key], single if k == "P" else prior, k) for k in p.METHODS
            }
            decisions = {k: data.pop("decision") for k, data in probes.items()}
            entries[key] = {**case, "decisions": decisions, "probes": probes}
    return [entries[case["id"]] for case in cases], audits


def schedule(items: list[Row], omitted: set[str]) -> Iterator[answers.Request]:
    for item in items:
        if item["id"] not in omitted:
            yield (item["id"], "B"), answers.render(item, "B")


def prepare(root: Path, directory: Path, output: Path) -> None:
    verify(root, WIKI)
    ((docs, cases),) = batches(root, WIKI)
    ranked, report = context_sources.align(docs, cases, context_sources.load(directory, WIKI))
    context_sources.validate(WIKI, report)
    folds = json.loads((RESULTS / "ranking.json").read_bytes())["studies"][WIKI]["rows"]
    keys = json.loads((RESULTS / f"{WIKI}-reading.json").read_bytes())["keys"]
    chosen = json.loads((RESULTS / "context-read.json").read_bytes())["studies"][WIKI]["rows"]
    earlier = {r["id"]: r["prompts"]["B"] for r in chosen}
    inventory, pool, options, prompts = [], {}, {}, {}
    for i, (case, key, record) in enumerate(zip(cases, keys, folds, strict=True)):
        check(key == answer_sources.identity(WIKI, case.id), "Changed case order")
        texts = [answer_sources.excerpt(case.question, doc, article=True)[0]
                 for doc in ranked[case.id][:5]]
        item = {"id": key, "question": case.question, "passages": {"B": texts}}
        pool[key] = item
        prompts[key] = hash_value(answers.render(item, "B"))
        if key in earlier:
            check(earlier[key] == prompts[key], "Incompatible reader settings")
        selected = describe(item, i, record["fold"])
        if selected is not None:
            row, titles = selected
            inventory.append(row)
            options[key] = titles
    check(len(pool) == 1000 and len(earlier) == 100 and len(inventory) == 353,
          "Unexpected positive cohort")
    refs = {answer_sources.identity(WIKI, key): values
            for key, values in answer_sources._answers(WIKI, root).items()}
    truth = {k: {"references": refs[k], "options": options.get(k, [])} for k in pool}
    rows, records = resolve(inventory, pool, truth)
    items = [pool[k] for k in sorted(pool)]
    save(output / "questions.json", items)
    save(output / "references.json", truth)
    save(output / "projection-inputs.json", {
        "protocol": PROTOCOL, "official": report, "rows": rows, "history": records,
        "prompts": prompts, "reused": sorted(earlier),
        "inputs": hash_value(items), "references": hash_value(truth),
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    parser.add_argument("--sag", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    dest = fresh(args.out)
    print("Projection", dest.name, flush=True)
    prepare(args.root, args.sag, dest)


if __name__ == "__main__":
    main()
