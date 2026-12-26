"""Lock first-use and recurring requests against the same dated source snapshot."""

import argparse
import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import answers, routes
from scripts.value import compare_passages as links
from scripts.value import projection as p
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.positive import LABELS
from scripts.value.positive_inputs import winner
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh
from scripts.value.work_study import lookup

PROTOCOL = "routes-1"
SPLITS = ("unseen", "ordinary", "single")
METHODS = "TUKP"
Records = list[routes.Example]
Outcome = Callable[[str], str]


def _ticket(item: Row, headers: list[str]) -> tuple[p.Ticket, routes.Terms]:
    match = links._match(links.words(item["question"]), headers)
    if not match:
        raise ValueError("No pair in request")
    words, i, first, j, second = match
    key = frozenset(hash_value([PROTOCOL, w]) for w in words)
    return p.Ticket(hash_value(words), (first, second), (i, j)), key


def identify(item: Row) -> tuple[str, routes.Terms]:
    ticket, terms = _ticket(item, [d.partition("\n")[0] for d in item["passages"]["B"]])
    return ticket.workflow, terms


def history(
    held: int, rows: list[Row], features: Row, groups: list[int], label: Outcome,
    *, single: bool = False,
) -> Records:
    first, past, _, _ = crossfit(held)
    active = (first,) if single else past
    records = []
    for q, f in zip(rows, groups, strict=True):
        if f in active:
            key = frozenset(features[q["workflow"]])
            value = label(q["id"])
            check(value in LABELS, "Unexpected outcome")
            records.append(routes.Example(key, q["signs"], value))
    return records


def _choose(method: str, terms: routes.Terms, old: Records, tree: routes.Tree | None) -> p.Plan:
    if method == "P":
        return routes.borrow(old, terms)
    if tree is not None and method in ("T", "U"):
        return tree.select(terms)
    raise ValueError("Missing tree or invalid policy")


def _result(plan: p.Plan, side: str | None, opened: set[int]) -> Row:
    return {"plan": asdict(plan), "side": side, "opened": sorted(opened)}


def live(item: Row, method: str, old: Records, tree: routes.Tree | None) -> Row:
    start = perf_counter_ns()
    docs = item["passages"]["B"]
    headers = [doc.partition("\n")[0] for doc in docs]
    ticket, terms = _ticket(item, headers)
    opened: set[int] = set()

    def fetch(i: int) -> str:
        opened.add(i)
        return docs[i].partition("\n")[2]

    if method == "K":
        plan = p.Plan()
        nearest = [(e.signs, e.winner) for e in routes.closest(old, terms)]
        signs = {}
        if nearest:
            for path in p.PATHS:
                signs.update(p.read(ticket, headers, fetch, path).signs)
        side = lookup(nearest, signs, "nearest")
    else:
        plan = _choose(method, terms, old, tree)
        data = p.read(ticket, headers, fetch, plan.path).signs if plan.path else {}
        side = p.decide(plan, data)
    return {**_result(plan, side, opened), "elapsed_us": elapsed(start)}


def expected(
    q: Row, terms: routes.Terms, method: str, old: Records, tree: routes.Tree | None,
) -> Row:
    if method == "K":
        opened = q["open"]["link"] if routes.closest(old, terms) else []
        return _result(p.Plan(), routes.nearby(old, terms, q["signs"]), set(opened))
    plan = _choose(method, terms, old, tree)
    accessed = q["open"][plan.path] if plan.path else []
    return _result(plan, p.decide(plan, q["signs"]), set(accessed))


def validate_probe(probe: Row, match: Row) -> None:
    duration = probe["elapsed_us"]
    check(type(duration) is int and duration > 0 and probe == {**match, "elapsed_us": duration},
          "Changed operation, choice, access or timing")


def partitions(rows: list[Row], features: Row, split: str) -> list[int]:
    check(split in SPLITS, "Unknown split")
    terms = [frozenset(features[q["workflow"]]) for q in rows]
    if split == "unseen":
        return routes.assign(terms)
    return [q["fold"] for q in rows]


def _training(old: Records) -> str:
    return hash_value([(sorted(x.terms), x.signs, x.winner) for x in old])


def run(
    rows: list[Row], features: Row, split: str, label: Outcome,
    items: Row | None = None, capture: Row | None = None,
) -> Row:
    check((items is None) != (capture is None), "Choose one evidence source")
    groups = partitions(rows, features, split)
    audits, recorded = {}, {}
    for h in range(FOLDS):
        old = history(h, rows, features, groups, label, single=split == "single")
        info: Row = {"history": _training(old), "count": len(old), "trees": {}}
        rules = {}
        for method in "TU":
            start = perf_counter_ns()
            rules[method] = tree = routes.fit(old, symmetric=method == "T")
            took = elapsed(start)
            if capture is not None:
                took = capture["audit"][str(h)]["trees"][method]["elapsed_us"]
                check(type(took) is int and took > 0, "Missing preparation time")
            info["trees"][method] = {
                "tree": hash_value(asdict(tree)), "splits": tree.splits, "elapsed_us": took,
            }
        audits[str(h)] = info
        for q, group in zip(rows, groups, strict=True):
            if group != h:
                continue
            terms = frozenset(features[q["workflow"]])
            if split == "unseen":
                check(all(e.terms != terms for e in old), "A test vocabulary appeared in training")
            key = q["id"]
            recorded[key] = {}
            for method in METHODS:
                rule = rules.get(method)
                if items is not None:
                    row = live(items[key], method, old, rule)
                elif capture is not None:
                    row = capture["records"][key][method]
                else:
                    raise ValueError("Missing evidence")
                validate_probe(row, expected(q, terms, method, old, rule))
                recorded[key][method] = row
    result = {"folds": groups, "audit": audits, "records": recorded}
    check(len(recorded) == len(rows) and (capture is None or capture == result),
          "Different prior work or operations")
    return result


def prepare(inputs: Path, plan: Row) -> Row:
    items = {r["id"]: r for r in answers.verified(inputs / "questions.json", plan["inputs"])}
    rows = plan["rows"]
    features = {}
    for q in rows:
        key, terms = identify(items[q["id"]])
        check(key == q["workflow"] and features.setdefault(key, sorted(terms)) == sorted(terms),
              "Changed signature")
    refs = answers.verified(inputs / "references.json", plan["references"])

    def label(key: str) -> str:
        return winner(refs[key]["options"], refs[key]["references"])

    return {
        "protocol": PROTOCOL, "parent": hash_value(plan), "terms": features,
        "trials": {s: run(rows, features, s, label, items=items) for s in SPLITS},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    folder = fresh(args.out)
    print("Locked routes", folder.name, flush=True)
    original = json.loads((RESULTS / "projection-inputs.json").read_bytes())
    save(folder / "routes.json", prepare(args.inputs, original))


if __name__ == "__main__":
    main()
