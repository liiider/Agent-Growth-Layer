"""Benchmark full, localized and prevalidated comparison updates with identical lineage."""

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from agent_growth.comparisons import ComparisonPlan, _Operation, _Review

from benchmark.protocol import check, hash_value
from scripts.value import procedures as ops
from scripts.value import revision_study as rev
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh
from server.storage.events import digest

VARIANTS = ("all", "local", "linear", "cached")
Versions = list[tuple[rev.Plans, list[rev.Change]]]
Scenario = tuple[list[Row], list[Row], list[list[Row]], str]
PROTOCOL = "comparison-update-1"


@dataclass(frozen=True)
class Prepared:
    payload: Row
    tests: tuple[tuple[str, bool], ...]


def prepare(row: Row) -> Prepared:
    record = _Review.model_validate({
        "workflow": row["workflow"], "revision": ops.REVISION, "run_id": row["id"],
        "signs": row["signs"], "winner": row["winner"],
    })
    tests = tuple((k, (v == "lt") == (record.winner == "left"))
                  for k, v in record.signs.items() if v != "eq")
    return Prepared(record.model_dump(mode="json"), tests)


def cached(entries: list[Prepared]) -> ComparisonPlan:
    rows = sorted((e.payload for e in entries), key=lambda r: r["run_id"])
    check(len({r["workflow"] for r in rows}) == 1
          and len({r["run_id"] for r in rows}) == len(rows), "Invalid cache")
    check(len({k for row in rows for k in row["signs"]}) <= 16, "Too many fields")
    counts: dict[str, list[tuple[bool, str]]] = defaultdict(list)
    for item in entries:
        for k, direction in item.tests:
            counts[k].append((direction, item.payload["winner"]))
    support = 0
    best = []
    for key, uses in sorted(counts.items()):
        if len(uses) < max(support, 3) or {w for _, w in uses} != set(ops.SIDES):
            continue
        if len({d for d, _ in uses}) != 1:
            continue
        if len(uses) > support:
            best = []
            support = len(uses)
        best.append(_Operation(field=key, direction="min" if uses[0][0] else "max"))
    return ComparisonPlan(
        workflow=rows[0]["workflow"], revision=ops.REVISION, tasks=len(rows),
        history_sha256=digest(rows), support=support, operations=tuple(best),
    )


def schedule(history: list[Row], updates: list[Row], mode: str) -> list[list[Row]]:
    return [delta for _, delta in rev.events(history, mode, updates)]


def _rules(plans: rev.Plans, keys: list[str]) -> rev.Rules:
    return {k: {(p.field, p.direction) for p in plans[k].operations}
            for k in keys if k in plans and plans[k].operations}


def simulate(
    history: list[Row], tasks: list[Row], sequence: list[list[Row]], mode: str, variant: str,
) -> Versions:
    check(variant in VARIANTS and mode in rev.METHODS, "Wrong method")
    raw: dict[str, list[Row]] = defaultdict(list)
    seen = {r["id"] for r in history + tasks}
    check(len(seen) == len(history) + len(tasks), "Overlapping observations")
    for q in history:
        raw[q["workflow"]].append(q)
    groups: dict[str, list[Row]] = defaultdict(list)
    for q in tasks:
        if "workflow" in q:
            groups[q["workflow"]].append(q)
    indexes = {} if variant == "linear" else rev.index(groups)
    prepared = {r["id"]: prepare(r) for r in history} if variant == "cached" else {}

    def fit(rows: dict[str, list[Row]]) -> rev.Plans:
        if variant == "cached":
            return {k: cached([prepared[r["id"]] for r in v]) for k, v in rows.items() if v}
        return ops._fit([row for group in rows.values() for row in group])

    previous = fit(raw)
    versions: Versions = [(previous, [])]
    for delta in sequence:
        patch: dict[str, list[Row]] = defaultdict(list)
        for item in delta:
            if mode == "add":
                check(item["id"] not in seen, "Repeated feedback")
                seen.add(item["id"])
                if variant == "cached":
                    prepared[item["id"]] = prepare(item)
            patch[item["workflow"]].append(item)
        changed = {}
        for key, diff in patch.items():
            prior = raw.get(key, [])
            if mode == "add":
                changed[key] = prior + diff
            else:
                gone = {r["id"] for r in diff}
                selected = [r for r in prior if r["id"] in gone]
                check(len(selected) == len(diff) and selected == diff, "Invalid withdrawal")
                changed[key] = [r for r in prior if r["id"] not in gone]
        if variant == "all":
            current = fit({**raw, **changed})
        else:
            current = {k: v for k, v in previous.items() if k not in patch}
            current.update(fit(changed))
        keys = sorted(patch.keys() & groups.keys())
        if variant == "linear":
            changes = rev._plain(_rules(previous, keys), _rules(current, keys), keys, groups)
        else:
            changes, _ = rev._measured(previous, current, keys, indexes)
        versions.append((current, changes))
        if mode == "add":
            previous = current
            raw.update(changed)
    return versions


def trace(versions: Versions) -> str:
    return hash_value([({k: v.model_dump(mode="json") for k, v in plans.items()}, diff)
                       for plans, diff in versions])


def groups(inputs: Row, grades: Row):
    history = [q for q in inputs["history"] if "workflow" in q]
    for suffix in ("", "_m"):
        first = inputs["trials"]["main" + suffix]
        last = inputs["trials"]["next" + suffix]
        updates = rev.lessons(first, grades["scores"]["main" + suffix])
        for method in rev.METHODS:
            tasks = last if method == "add" else first + last
            yield method + suffix, (history, tasks, schedule(history, updates, method), method)


def timing(args: Scenario) -> Row:
    baseline = None
    wall = []
    for i in range(5):
        trial = {}
        start = i % len(VARIANTS)
        for variant in VARIANTS[start:] + VARIANTS[:start]:
            then = perf_counter_ns()
            run = simulate(*args, variant)
            trial[variant] = perf_counter_ns() - then
            if baseline is None:
                baseline = run
            check(run == baseline, "Different evidence, proposals or impact")
        wall.append(trial)
    assert baseline is not None
    return {"ns": wall, "trace": trace(baseline)}


def measure(times: list[Row]) -> Row:
    check(len(times) == 5 and all(set(v) == set(VARIANTS) and all(type(s) is int and s > 0
          for s in v.values()) for v in times), "Incomplete timings")
    compared = {}
    for key in ("all", "local", "linear"):
        ratios = [v[key] / v["cached"] for v in times]
        compared[key] = {"ratio": median(ratios), "faster": sum(r > 1 for r in ratios)}
    return {
        "median_ns": {k: median(v[k] for v in times) for k in VARIANTS}, "compared": compared,
        "signal": all(d["ratio"] >= (3 if k == "all" else 1.5) and d["faster"] >= 4
                      for k, d in compared.items()),
    }


def replay(record: Row, inputs: Row, scores: Row) -> Row:
    check(record["protocol"] == PROTOCOL and record["sources"] == hash_value([inputs, scores]),
          "Changed update inputs")
    results = {}
    for name, args in groups(inputs, scores):
        trial = record["groups"][name]
        original = simulate(*args, "local")
        check(trace(original) == trial["trace"], "Different update trace")
        for variant in ("all", "linear", "cached"):
            check(simulate(*args, variant) == original, "Different update strategy")
        results[name] = measure(trial["ns"])
    check(results.keys() == record["groups"].keys(), "Additional events")
    return {"timings": results, "signal": all(results[n]["signal"] for n in ("remove", "add"))}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Audit", folder.name, flush=True)
    inputs = json.loads((RESULTS / "procedures.json").read_bytes())
    grades = json.loads((RESULTS / "procedure-scores.json").read_bytes())
    results = {name: timing(args) for name, args in groups(inputs, grades)}
    record = dict(protocol=PROTOCOL, sources=hash_value([inputs, grades]), groups=results)
    replay(record, inputs, grades)
    save(folder / "incremental.json", record)


if __name__ == "__main__":
    main()
