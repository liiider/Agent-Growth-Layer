"""Study selection from outputs of read-only procedures. No recipient scores here."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from benchmark.protocol import check, hash_value
from scripts.value import answer_sources, step_inputs, step_policy, step_reader
from scripts.value import outcome_review as review
from scripts.value.answer_scoring import tokenize
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import WIKI
from scripts.value.procedures import WORKERS
from scripts.value.robust_study import RESULTS, save
from scripts.value.team import elapsed, fresh

PROTOCOL = "outcome-requests-1"
SEEDS = range(5)
LIMITS = (10, 20, 40, 80)
KEYS = {"id", "worker", "role", "nav", "goal", "n", "options"}


def lesson(row: Row, worker: str) -> Row:
    values: Row = {"worker": worker, "id": answer_sources.identity(WIKI, row["_id"])}
    docs = [name + "\n" + " ".join(parts) for name, parts in row["context"]]
    q = step_reader.anchor(row["question"], docs)
    if q:
        available = step_reader.outcomes(q, docs)
        values.update(step_inputs.features(q), expert=step_reader.expert(q),
                      options={k: hash_value(tokenize(v)) for k, v in available.items()},
                      verified=hash_value(tokenize(row["answer"])))
    return values


def sequence(records: list[Row], mode: str, seed: int) -> list[int]:
    ordinal = {r["id"]: i for i, r in enumerate(records)}
    offered = [{k: v for k, v in r.items() if k in KEYS} for r in records]
    ids = []

    def ask(key: str) -> str:
        i = ordinal[key]
        ids.append(i)
        return records[i]["verified"]

    selected = review.select(offered, ask, len(records), mode, seed)
    check(ids == [ordinal[r["id"]] for r in selected], "Feedback used without review")
    return ids


def _manual(records: list[Row], tasks: list[Row]) -> list[str | None]:
    # Apply an engineer's existing procedure unless its terminal already gave a wrong answer.
    blocked = {row["expert"].partition(".")[2] for row in records
               if row["expert"] in row["options"]
               and row["options"][row["expert"]] != row["verified"]}
    return [r.get("expert") if r.get("expert") and r["expert"].partition(".")[2]
            not in blocked else None for r in tasks]


def choices(records: list[Row], original: list[Row], tasks: list[Row], *, controls: bool) -> Row:
    check(all(not (r.keys() - (KEYS - {"worker"} | {"expert", "prompt"})) for r in tasks),
          "Unexpected recipient information")
    selected = {r["id"] for r in records}
    check(len(selected) == len(records) and not selected.intersection(r["id"] for r in tasks),
          "Overlapping tasks")
    decisions = {}
    for mode in review.GROUPINGS if controls else ("parts",):
        book = review.Book(mode)
        for row in records:
            book.add(row, row["verified"])
        decisions[mode] = [book.propose(r) for r in tasks]
    if controls:
        approved = [r for r in original if r["id"] in selected]
        check(len(approved) == len(records), "Missing control rows")
        paths = step_policy.fit(approved)
        decisions["nearest"] = [paths.nearest(r) if "nav" in r else None for r in tasks]
        decisions["traced"] = [paths.lookup(r) if "nav" in r else None for r in tasks]
        decisions["reviewed_manual"] = _manual(records, tasks)
    return decisions


def schedules(history: list[Row]) -> Row:
    return {str(s): {k: sequence(history, k, s) for k in review.METHODS} for s in SEEDS}


def batches(archive: Row) -> Iterator[tuple[int, int, str, list[Row]]]:
    pool = archive["history"]
    for s in SEEDS:
        for method in review.METHODS:
            chosen = archive["sequences"][str(s)][method]
            limits = (*LIMITS, len(chosen)) if s == 0 else (40,)
            for n in limits:
                check(n <= len(chosen), "Not enough reviewable tasks")
                yield s, n, method, [pool[i] for i in chosen[:n]]


def verify(archive: Row, prior: Row) -> None:
    check(archive["protocol"] == PROTOCOL and len(archive["history"]) == 400, "Wrong study")
    for r, base in zip(archive["history"], prior["history"], strict=True):
        comparable = {k: v for k, v in base.items() if k not in {"teaching", "read"}}
        inputs = {k: v for k, v in r.items() if k not in {"verified", "expert", "options"}}
        check(inputs == comparable, "Wrong source for review")
        if "nav" in r:
            step_inputs.validate({k: v for k, v in {**r, "prompt": r["verified"]}.items()
                                  if k not in ("worker", "verified")}, training=False)
            options = r["options"]
            if base["teaching"] in options:
                right = options[base["teaching"]] == r["verified"]
                check(base["read"] == ("correct" if right else "incorrect"), "Different label")
            else:
                check(base["read"] in ("missing", "unknown"), "Missing output")
        else:
            check(r.keys() == {"id", "worker"}, "Unexpected teaching evidence")
    check(archive["sequences"] == schedules(archive["history"]), "Unreplayable review order")
    check(all(v > 0 for v in archive["time_us"].values()), "Missing measurement")


def proposals(archive: Row, prior: Row) -> Iterator[tuple[int, int, str, str, Row]]:
    for seed, count, method, picked in batches(archive):
        for name, rows in prior["trials"].items():
            decisions = choices(picked, prior["history"], rows, controls=method == "active")
            yield seed, count, method, name, decisions


def locks(archive: Row, prior: Row) -> str:
    return hash_value([[s, n, k, a, hash_value(v)] for s, n, k, a, v in proposals(archive, prior)])


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("data/benchmarks"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    folder = fresh(args.out)
    print("Preparing", folder.name, flush=True)
    base = json.loads((RESULTS / "steps-first.json").read_bytes())
    start = perf_counter_ns()
    rows = [lesson(r, WORKERS[i // 100])
            for i, r in enumerate(step_inputs.history_records(args.root))]
    prep = elapsed(start)
    start = perf_counter_ns()
    orders = schedules(rows)
    timing = {"history": prep, "sequences": elapsed(start)}
    public = {"history": rows, "sequences": orders, "time_us": timing, "protocol": PROTOCOL}
    verify(public, base)
    start = perf_counter_ns()
    public["first"] = locks(public, base)
    timing["decisions"] = elapsed(start)
    save(folder / "outcome-orders.json", public)
    print("Reviewable", len(orders["0"]["active"]), "first", public["first"])


if __name__ == "__main__":
    main()
