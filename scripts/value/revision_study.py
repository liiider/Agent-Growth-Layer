"""Validate each counterfactual proposal against an independent full replay."""

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from agent_growth.comparisons import ComparisonIndex, ComparisonPlan, index_comparisons

from benchmark.protocol import check, hash_value
from scripts.value import procedures as ops
from scripts.value.decisions import Row
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import fresh

METHODS = ("remove", "worker", "add")
PROTOCOL = "comparison-revision-1"
Plans = dict[str, ComparisonPlan]
Change = tuple[str, str, str | None, str | None]
Rules = dict[str, set[tuple[str, str]]]


def lessons(items: list[Row], grades: Row) -> list[Row]:
    rows = []
    for q in items:
        if "workflow" in q:
            choices = [k for k in ops.SIDES if grades[q["id"]][k]["exact"]]
            rows.append({k: q[k] for k in ("id", "workflow", "signs", "role")})
            rows[-1]["winner"] = choices[0] if len(choices) == 1 else "neither"
    return rows


def events(
    rows: list[Row], method: str, updates: list[Row],
) -> Iterator[tuple[list[Row], list[Row]]]:
    check(method in METHODS, "Unknown change")
    if method == "add":
        for row in updates:
            rows = [*rows, row]
            yield rows, [row]
    elif method == "remove":
        for i, row in enumerate(rows):
            yield rows[:i] + rows[i + 1:], [row]
    else:
        for key in sorted({r["worker"] for r in rows}):
            yield [r for r in rows if r["worker"] != key], [r for r in rows if r["worker"] == key]


def reference(history: list[Row]) -> Rules:
    # Independently derive the two possible directions of each field.
    options: dict[str, Counter[tuple[str, str]]] = defaultdict(Counter)
    for key in {r["workflow"] for r in history}:
        batch = [r for r in history if r["workflow"] == key]
        for name in {v for r in batch for v in r["signs"]}:
            usable = [r for r in batch if r["signs"].get(name) in ("lt", "gt")]
            if len(usable) < 3 or {r["winner"] for r in usable} != set(ops.SIDES):
                continue
            directions = {(r["signs"][name] == "lt") == (r["winner"] == "left")
                          for r in usable}
            if len(directions) == 1:
                options[key][name, "min" if True in directions else "max"] = len(usable)
    return {k: {p for p, n in votes.items() if n == max(votes.values())}
            for k, votes in options.items()}


def direct(rules: Rules, task: Row) -> str | None:
    answer = None
    for name, direction in rules.get(task.get("workflow", ""), ()):
        value = task["signs"].get(name)
        if value is None or value == "eq":
            return None
        side = "left" if (value, direction) in {("lt", "min"), ("gt", "max")} else "right"
        if answer and answer != side:
            return None
        answer = side
    return answer


def fit(rows: list[Row], costs: Counter[str]) -> tuple[Plans, Rules]:
    start = perf_counter_ns()
    plans = ops._fit(rows)
    costs["fit"] += perf_counter_ns() - start
    rules = reference(rows)
    current = {k: {(p.field, p.direction) for p in v.operations}
               for k, v in plans.items() if v.operations}
    check(rules == current, "Rule mismatch")
    return plans, rules


def index(groups: dict[str, list[Row]]) -> dict[str, ComparisonIndex]:
    return {
        k: index_comparisons([dict(workflow=k, revision=ops.REVISION, signs=r["signs"],
                                   run_id=r["id"], role=r["role"]) for r in tasks])
        for k, tasks in groups.items()
    }


def _measured(
    old: Plans, new: Plans, scoped: list[str], indexes: dict[str, ComparisonIndex],
) -> tuple[list[Change], int]:
    changes = []
    examined = 0
    for k in scoped:
        before, after = old.get(k), new.get(k)
        report = indexes[k].compare(before=before, after=after)
        check(report.before_history == (before.history_sha256 if before else None)
              and report.after_history == (after.history_sha256 if after else None)
              and report.before_history != report.after_history, "Wrong source scope")
        examined += report.examined
        changes.extend((c.run_id, c.role, c.before, c.after) for c in report.changes)
    return sorted(changes), examined


def _plain(
    old: Rules, new: Rules, scoped: list[str], groups: dict[str, list[Row]],
) -> list[Change]:
    return sorted((row["id"], row["role"], a, b)
                  for k in scoped if old.get(k) != new.get(k)
                  for row in groups[k] if (a := direct(old, row)) != (b := direct(new, row)))


def _event(
    before: tuple[Plans, Rules], after: tuple[Plans, Rules], delta: list[Row],
    tasks: list[Row], groups: dict[str, list[Row]], indexes: dict[str, ComparisonIndex],
    costs: Counter[str],
) -> tuple[Row, list[Change]]:
    old, a = before
    new, b = after
    roles: dict[str, set[str]] = defaultdict(set)
    for r in delta:
        roles[r["workflow"]].add(r["role"])
    scoped = sorted(roles.keys() & indexes.keys())
    start = perf_counter_ns()
    changes, examined = _measured(old, new, scoped, indexes)
    costs["grouped"] += perf_counter_ns() - start
    start = perf_counter_ns()
    plain = _plain(a, b, scoped, groups)
    costs["plain"] += perf_counter_ns() - start
    start = perf_counter_ns()
    full = sorted((q["id"], q["role"], x, y) for q in tasks
                  if (x := direct(a, q)) != (y := direct(b, q)))
    costs["full"] += perf_counter_ns() - start
    check(full == changes == plain, "Inconsistent impact or missed deferral")
    touched = [r for k in scoped for r in groups[k]]
    previous = {r["id"] for r in touched if direct(a, r)}
    keys = {r["id"]: r["workflow"] for r in touched}
    check({i for i, _, x, _ in full if x} == previous & {r[0] for r in full},
          "Inconsistent reverse lookup")
    counts = dict(
        events=1, active=int(bool(changes)), full=len(tasks), scoped=len(touched),
        previous=len(previous), op=sum(len(groups[k]) for k in scoped if a.get(k) != b.get(k)),
        distinct=examined, changed=len(changes), new=sum(not x for _, _, x, _ in changes),
        withdrawn=sum(not y for _, _, _, y in changes),
        flipped=sum(bool(x and y) for _, _, x, y in changes),
        other_role=sum(role not in roles[keys[i]] for i, role, _, _ in changes),
    )
    return counts, changes


def run(
    history: list[Row], tasks: list[Row], method: str, updates: list[Row] | None = None,
) -> tuple[Row, Row]:
    updates = updates or []
    records = history + tasks + updates
    check(len({r["id"] for r in records}) == len(records), "Overlapping tasks")
    check(all("winner" not in r for r in tasks), "Label leakage")
    groups: dict[str, list[Row]] = defaultdict(list)
    for q in tasks:
        if "workflow" in q:
            groups[q["workflow"]].append(q)
    start = perf_counter_ns()
    indexes = index(groups)
    costs = Counter(build=perf_counter_ns() - start)
    baseline = fit(history, costs)
    totals = Counter()
    ids = set()
    traces = []
    for rows, diff in events(history, method, updates):
        after = fit(rows, costs)
        counts, changes = _event(baseline, after, diff, tasks, groups, indexes, costs)
        totals.update(counts)
        ids.update(r[0] for r in changes)
        traces.append([sorted(r["id"] for r in diff), counts, changes])
        if method == "add":
            baseline = after
    totals["unique"] = len(ids)
    totals["requests"] = len(tasks)
    totals["indexed"] = sum(map(len, groups.values()))
    signal = (totals["changed"] > 0 and 2 * totals["distinct"] <= totals["op"]
              and 2 * totals["changed"] <= totals["scoped"])
    return {**totals, "signal": signal, "trace": hash_value(traces)}, dict(costs)


def study(inputs: Row, scores: Row) -> tuple[Row, Row]:
    history = [r for r in inputs["history"] if "workflow" in r]
    reports, timing = {}, {}
    for suffix in ("", "_m"):
        first = inputs["trials"]["main" + suffix]
        second = inputs["trials"]["next" + suffix]
        additions = lessons(first, scores["scores"]["main" + suffix])
        for method in METHODS:
            add = method == "add"
            name = method + suffix
            reports[name], timing[name] = run(
                history, second if add else first + second, method, additions if add else None,
            )
    return reports, timing


def replay(record: Row, inputs: Row, scores: Row) -> Row:
    results, timing = study(inputs, scores)
    check(record["protocol"] == PROTOCOL and record["sources"] == hash_value([inputs, scores])
          and record["results"] == results and len(record["ns"]) == 5, "Different revision audit")
    for log in record["ns"]:
        check(log.keys() == timing.keys(), "Different events")
        for key, parts in log.items():
            check(parts.keys() == timing[key].keys()
                  and all(type(n) is int and n > 0 for n in parts.values()), "Missing times")
    return {"groups": results, "signal": results["remove"]["signal"] and results["add"]["signal"]}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Audit", folder.name, flush=True)
    inputs = json.loads((RESULTS / "procedures.json").read_bytes())
    scores = json.loads((RESULTS / "procedure-scores.json").read_bytes())
    results, first = study(inputs, scores)
    times = [first]
    for _ in range(4):
        repeat, timing = study(inputs, scores)
        check(repeat == results, "Unstable impact")
        times.append(timing)
    data = dict(protocol=PROTOCOL, sources=hash_value([inputs, scores]), ns=times, results=results)
    replay(data, inputs, scores)
    save(folder / "revision.json", data)


if __name__ == "__main__":
    main()
