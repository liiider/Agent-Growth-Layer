"""Use locked public five-document inputs to measure three shorter readings."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import answers, bridge
from scripts.value.context_units import size
from scripts.value.decisions import Row
from scripts.value.local_answers import inspect_calls
from scripts.value.positive_inputs import WIKI
from scripts.value.robust_study import RESULTS, save
from scripts.value.strong import recipient
from scripts.value.team import elapsed, fresh


def archive(name: str) -> Row:
    return json.loads((RESULTS / f"{name}.json").read_bytes())


def _timed(row: Row, saved: Row | None, *fields: str) -> Row:
    if saved is None:
        return row
    for name in fields:
        check(type(saved[name]) is int and saved[name] > 0, "Invalid context preparation time")
        row[name] = saved[name]
    check(row == saved, "Source, selected material or answer evidence changed")
    return row


def frame(data: Row, group: int, old: Row | None = None) -> tuple[Row, Row]:
    question, docs = data["question"], data["passages"]["B"]
    start = perf_counter_ns()
    pair, path = bridge.linked(question, docs)
    link_us = elapsed(start)
    passages = {"B": docs, "F": docs[:1], "P": docs[:2], "L": pair}
    start = perf_counter_ns()
    profile = bridge.terms(question, docs)
    sizes = {k: size(v) for k, v in passages.items()}
    term_us = elapsed(start)
    item = {**data, "passages": passages}
    row = {
        "id": data["id"], "fold": group, "link": path, "terms": profile, "bytes": sizes,
        "prompts": {k: hash_value(answers.render(item, k)) for k in passages},
        "link_us": link_us, "term_us": term_us,
    }
    return item, _timed(row, old, "link_us", "term_us")


def order(key: str, reuse: set[str], prompts: Row) -> list[str]:
    methods = ["F"]
    if key not in reuse:
        methods.append("P")
    if prompts["L"] != prompts["P"]:
        methods.append("L")
    return sorted(methods, key=lambda a: hash_value([bridge.STUDY, key, a]))


def schedule(items: list[Row], reuse: set[str]) -> Iterator[answers.Request]:
    for item in items:
        key = item["id"]
        prompts = {k: answers.render(item, k) for k in "FPL"}
        for arm in order(key, reuse, prompts):
            yield (key, arm), prompts[arm]


def prepare(folder: Path, parent: Row, locked: Row | None = None) -> tuple[list[Row], Row]:
    work = answers.verified(folder / "questions.json", parent["inputs"])
    pairs = {q["id"] for q in parent["rows"]}
    keys = archive(WIKI + "-reading")["keys"]
    folds = archive("ranking")["studies"][WIKI]["rows"]
    groups = dict(zip(keys, [r["fold"] for r in folds], strict=True))
    common = archive("context-read")["studies"][WIKI]["rows"]
    shared = {r["id"]: r["prompts"]["P"] for r in common}
    old = {q["id"]: q for q in locked["rows"]} if locked is not None else {}
    items, rows = [], []
    for task in work:
        key = task["id"]
        if key in pairs:
            continue
        item, capture = frame(task, groups[key], old.get(key))
        stamps = capture["prompts"]
        check(stamps["B"] == parent["prompts"][key]
              and (key not in shared or stamps["P"] == shared[key]), "Reader misalignment")
        rows.append(capture)
        items.append(item)
    ids = {r["id"] for r in rows}
    reuse = set(shared) & ids
    check(ids == groups.keys() - pairs and len(ids) == len(items) == 647
          and set(shared) == set(parent["reused"]), "Missing or duplicate task")
    count = sum(1 for _ in schedule(items, reuse))
    plan = {"protocol": bridge.STUDY, "reader": answers.META, "parent": hash_value(parent),
            "rows": rows, "reuse": sorted(reuse), "calls": count}
    check(locked is None or hash_value(locked) == hash_value(plan), "Study inputs changed")
    return items, plan


def locate(items: list[Row], truth: Row, saved: Row | None = None) -> Row:
    locations = {}
    for task in items:
        key = task["id"]
        refs = truth[key]["references"]
        start = perf_counter_ns()
        tags = bridge.hits(task["passages"], refs)
        entry = {"hits": tags, "boolean": bridge.boolean(refs), "us": elapsed(start)}
        old = saved[key] if saved is not None else None
        locations[key] = _timed(entry, old, "us")
    return locations


def mark(items: list[Row], calls: list[Row], truth: Row, reuse: set[str]) -> list[Row]:
    refs = {q["id"]: truth[q["id"]]["references"] for q in items}
    rows = [{**answers.mark(req, call, refs), "passages": 1 if req[0][1] == "F" else 2}
            for req, call in zip(schedule(items, reuse), calls, strict=True)]
    n = inspect_calls(schedule(items, reuse), calls, rows, refs)
    check(n == len(calls), "Changed reader call count")
    return rows


def verify(folder: Path, items: list[Row], truth: Row, study: Row, saved: Row | None = None) -> Row:
    calls = [json.loads(r) for r in (folder / "calls.jsonl").read_bytes().splitlines()]
    check(len(calls) == study["calls"], "Incomplete short reader batch")
    rows = mark(items, calls, truth, set(study["reuse"]))
    tags = locate(items, truth, saved["tags"] if saved is not None else None)
    labeled = [{**q, "hits": tags[q["id"]]["hits"]} for q in study["rows"]]
    policy = bridge.decisions(labeled, saved["policy"] if saved is not None else None)
    result = {"study": hash_value(study), "rows": rows, "tags": tags, "policy": policy}
    check(saved is None or hash_value(result) == hash_value(saved), "Changed linked reader")
    return result


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--runtime", type=Path, default=Path("data/transfer-runtime"))
    cli.add_argument("--inputs", type=Path, required=True)
    cli.add_argument("--out", type=Path)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--weights", type=Path)
    mode.add_argument("--verify-run", type=Path)
    args = cli.parse_args()
    parent = archive("projection-inputs")
    locked = None if args.prepare else archive("bridge-inputs")
    items, plan = prepare(args.inputs, parent, locked)
    if args.verify_run:
        truth = answers.verified(args.inputs / "references.json", parent["references"])
        verify(args.verify_run, items, truth, plan, archive("bridge"))
        print("Rechecked", plan["calls"], "short readings")
        return
    if not args.out:
        cli.error("--out is required for new output")
    folder = fresh(args.out)
    print("Short reader", folder.name, plan["calls"], "calls", flush=True)
    if args.prepare:
        save(folder / "bridge-inputs.json", plan)
        return
    requests = schedule(items, set(plan["reuse"]))
    with recipient(args.runtime, args.weights, folder) as client, (
        (folder / "calls.jsonl").open("x", encoding="utf8", newline="\n")
    ) as stream:
        answers.record(requests, lambda p: answers.complete(client, p), stream)
    truth = answers.verified(args.inputs / "references.json", parent["references"])
    save(folder / "bridge.json", verify(folder, items, truth, plan))


if __name__ == "__main__":
    main()
