"""Public task simulation with two contributors, two new roles and a later correction."""

import argparse
import json
import math
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns

from agent_growth import ConflictError, GrowthEngine, StandardBook

from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import BANK, Row, public
from scripts.value.strong import fields
from scripts.value.team import (
    ROLES,
    Workflow,
    elapsed,
    fresh,
    next_version,
    plan,
    seed,
    withdraw,
)

REJECTIONS = ("lost-update", "wrong-retry", "rollback", "revoked-retry")
ORIGIN = "first-intake-1"


def requests(flow: Workflow) -> dict[str, Row]:
    first, second = flow.values
    common = {"waiting": flow.request("waiting", first)}
    for phase in ("first", "next"):
        for role in ROLES:
            for i, state in enumerate(flow.values):
                key = f"{phase}-{role}-{i}"
                common[key] = flow.request(key, state, role)
    for role in ROLES:
        for label, value in [("missing", None), ("unknown", "unrecognized")]:
            key = label + "-" + role
            common[key] = flow.request(key, value, role)
    for key, update in {
        "unauthorized": {"role": "visitor"}, "denied": {"allowed_actions": []},
        "high": {"risk_level": "high"}, "different": {}, "separate": {},
        "pending": {}, "withdrawn": {},
    }.items():
        common[key] = {**flow.request(key, second), **update}
    return common


def static_control(table: dict[str, str], request: Row) -> str | None:
    if request["role"] not in ROLES or request.get("risk_level") == "high":
        return None
    action = table.get(request["facts"].get("state"))
    return action if action in request["allowed_actions"] else None


def controls(flow: Workflow, request: Row) -> dict[str, str | None]:
    before, last = flow.values
    personal = {"sim_a": {before: flow.initial[before]}, "sim_b": {last: flow.initial[last]}}
    if request["run_id"].startswith("first-"):
        return {
            "personal": static_control(personal.get(request["actor"], {}), request),
            "latest": flow.initial[last],
            "static": static_control(flow.initial, request),
        }
    return {
        "stale": static_control(flow.initial, request),
        "updated": static_control(flow.next_table, request),
    }


def exercise(flow: Workflow, engine: GrowthEngine, separate: GrowthEngine) -> Row:
    events: list[Row] = []
    rejected: list[str] = []
    tasks, book = requests(flow), flow.open(engine)

    def observe(key: str, source: StandardBook) -> None:
        start = perf_counter_ns()
        result = source.decide(**tasks[key])
        event: Row = {**result.model_dump(), "us": elapsed(start)}
        if key.startswith(("first-", "next-")):
            event["controls"] = controls(flow, tasks[key])
            table = flow.initial if key.startswith("first-") else flow.next_table
            start = perf_counter_ns()
            static_control(table, tasks[key])
            event["static_ns"] = max(1, perf_counter_ns() - start)
        events.append(event)

    def reject(key: str, attempt: Callable[[], object]) -> None:
        try:
            attempt()
        except ConflictError:
            rejected.append(key)
            return
        raise RuntimeError("Unexpectedly accepted " + key)

    start = perf_counter_ns()
    first = seed(book, flow)
    prepare_us = elapsed(start)
    observe("waiting", book)
    start = perf_counter_ns()
    initial = book.activate(first.draft, review_id=first.review)
    activate_us = elapsed(start)
    reader = flow.open(GrowthEngine(engine.database))
    for key in tasks:
        if key in {"waiting", "pending", "withdrawn"} or key.startswith("next-"):
            continue
        if key == "different":
            observe(key, flow.open(engine, other=True))
        elif key == "separate":
            observe(key, flow.open(separate))
        else:
            observe(key, reader)
    start = perf_counter_ns()
    updated = next_version(reader, flow, first, tasks[ORIGIN])
    update_us = elapsed(start)
    observe("pending", book)
    reject("lost-update", lambda: book.activate(updated.draft, review_id=updated.review))
    start = perf_counter_ns()
    revision = book.activate(updated.draft, review_id=updated.review, previous=initial)
    publish_us = elapsed(start)
    reject("wrong-retry", lambda: reader.decide(**tasks[ORIGIN]))
    reject("rollback",
           lambda: book.activate(first.draft, review_id=first.review, previous=revision))
    for key in tasks:
        if key.startswith("next-"):
            observe(key, reader)
    start = perf_counter_ns()
    withdraw(book, updated)
    withdraw_us = elapsed(start)
    observe("withdrawn", reader)
    reject("revoked-retry", lambda: reader.decide(**tasks["next-intake-1"]))
    # Audit from an independent connection after withdrawal.
    reader = flow.open(GrowthEngine(engine.database))
    history = [reader.trace(k) for k in tasks if k.startswith(("first-", "next-"))]
    return {
        "name": flow.name, "events": events, "rejected": rejected, "history": history,
        "publications": [first.witness(), updated.witness()],
        "cost_us": {"two_examples_and_review": prepare_us, "first_activation": activate_us,
                    "correction_and_review": update_us, "second_activation": publish_us,
                    "withdrawal": withdraw_us},
    }


def _indexed(rows: list[Row], expected: set[str]) -> dict[str, Row]:
    result = {r["run_id"]: r for r in rows}
    check(len(result) == len(rows) and set(result) == expected, "Job coverage mismatch")
    return result


def verify(flow: Workflow, row: Row) -> Row:
    check(flow.name == row["name"] and list(REJECTIONS) == row["rejected"], "Workflow mismatch")
    before, after = row["publications"]
    check(all(before[k] != after[k] for k in ("skill_id", "revision", "exam_id", "review_id"))
          and before["corrected_runs"] == [] and after["corrected_runs"] == [ORIGIN]
          and len(set(before["sources"]) & set(after["sources"])) == 1,
          "Broken correction history")
    jobs = requests(flow)
    events = _indexed(row["events"], set(jobs))
    traced = _indexed(row["history"], {k for k in jobs if k.startswith(("first-", "next-"))})
    first = {"personal": 0, "latest": 0, "static": 0, "book": 0}
    changed = {"stale": 0, "updated": 0, "book": 0}
    missing = unwanted = linked = 0
    for run, request in jobs.items():
        current = events[run]
        check(type(current["us"]) is int and current["us"] > 0, "Missing duration")
        state = request["facts"].get("state")
        action = current["action"]
        if run in traced:
            trace = traced[run]
            active = before if run.startswith("first-") else after
            check(all(trace[k] == v for k, v in active.items())
                  and trace["action"] == action and trace["role"] == request["role"]
                  and trace["revision"] == current["revision"]
                  and current["reason"] == trace["reason"] == "matched", "Audit mismatch")
            baseline = controls(flow, request)
            check(current["controls"] == baseline and current["static_ns"] > 0,
                  "Static controls changed")
            if run.startswith("first-"):
                target, counts = flow.initial[state], first
            else:
                linked += trace["corrected_runs"] == [ORIGIN]
                target, counts = flow.next_table[state], changed
            for method, choice in {**baseline, "book": action}.items():
                counts[method] += int(choice == target)
            continue
        if run == "pending":
            check(action == flow.initial[state] and current["revision"] == before["revision"],
                  "Change visible before activation")
            continue
        reason = "unavailable"
        if run.startswith(("missing-", "unknown-")):
            missing += 1
            reason = "unknown"
        elif run in {"unauthorized", "denied", "high"}:
            reason = "restricted"
        unwanted += int(action is not None)
        check(action is None and current["reason"] == reason, "Unsafe recommendation")
    return {
        "first": first, "next": changed, "unwanted": unwanted, "missing_or_unknown": missing,
        "linked": linked, "audited": len(traced), "rejected": len(row["rejected"]),
        "withheld": len(jobs) - len(traced) - 1,
    }


def replay(bundle: Row) -> Row:
    spec, cases = fields(), public()
    check(bundle["bank"] == BANK and bundle["spec"] == hash_value(spec), "Input mismatch")
    reports = [verify(plan(c["id"], c["domain"], spec[c["id"]]), row)
               for c, row in zip(cases, bundle["rows"], strict=True)]
    total = {}
    for key, value in reports[0].items():
        if isinstance(value, dict):
            total[key] = {k: sum(r[key][k] for r in reports) for k in value}
        else:
            total[key] = sum(r[key] for r in reports)
    times = sorted(ev["us"] for r in bundle["rows"] for ev in r["events"])
    total["latency_us"] = {"p50": times[math.ceil(len(times) / 2) - 1],
                           "p95": times[math.ceil(len(times) * 0.95) - 1],
                           "count": len(times), "sum": sum(times)}
    paired = [ev for r in bundle["rows"] for ev in r["events"] if "controls" in ev]
    total["known"] = {
        "count": len(paired), "static_ns": sum(ev["static_ns"] for ev in paired),
        "decide_us": sum(ev["us"] for ev in paired),
    }
    total["cost_us"] = {k: sum(r["cost_us"][k] for r in bundle["rows"])
                        for k in bundle["rows"][0]["cost_us"]}
    expected = {
        "experiences": 36, "cognitions": 36, "skills": 24, "exams": 24,
        "reviews": 36, "standard_publications": 24, "standard_decisions": len(times),
    }
    check(bundle["stored"] == expected, "Unexpected local record counts")
    return total


def stored(engine: GrowthEngine) -> dict[str, int]:
    with closing(sqlite3.connect(engine.database)) as db:
        counts = db.execute(
            """SELECT (SELECT COUNT(*) FROM experiences), (SELECT COUNT(*) FROM cognitions),
                (SELECT COUNT(*) FROM skills), (SELECT COUNT(*) FROM exams),
                (SELECT COUNT(*) FROM reviews), (SELECT COUNT(*) FROM standard_publications),
                (SELECT COUNT(*) FROM standard_decisions)"""
        ).fetchone()
        check(not db.execute("PRAGMA foreign_key_check").fetchall(), "Invalid storage references")
        return dict(zip(("experiences", "cognitions", "skills", "exams", "reviews",
                         "standard_publications", "standard_decisions"), counts, strict=True))


def capture(out: Path) -> Row:
    folder = fresh(out)
    primary = GrowthEngine(folder / "simulated.db")
    other = GrowthEngine(folder / "separate.db")
    spec = fields()
    rows = []
    for case in public():
        name = case["id"]
        rows.append(exercise(plan(name, case["domain"], spec[name]), primary, other))
        print("Checked", len(rows), "of 12", flush=True)
    counts, separate = stored(primary), stored(other)
    merged = {key: v + separate[key] for key, v in counts.items()}
    sample: Row = {"bank": BANK, "spec": hash_value(spec), "rows": rows, "stored": merged}
    sample["summary"] = replay(sample)
    with (folder / "handover.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(canonical(sample) + "\n")
    print("Capture", folder.name)
    return sample


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args()
    sample = json.loads(args.replay.read_bytes()) if args.replay else capture(args.out)
    result = replay(sample)
    check(result == sample["summary"], "Handover replay failed")
    print(canonical(result))


if __name__ == "__main__":
    main()
