"""Measure on-disk serial vs batched decisions with the same roles and review policy."""

import argparse
import json
from collections.abc import Iterator
from pathlib import Path
from time import perf_counter_ns

from agent_growth import GrowthEngine

from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import BANK, Row, public
from scripts.value.handover import static_control
from scripts.value.strong import fields
from scripts.value.team import ROLES, Workflow, elapsed, fresh, plan, seed, withdraw
from server.models.standard import Request
from server.storage.events import digest
from server.storage.sqlite import connect

ARMS = ("serial", "batch", "static_serial", "static_batch")


def inputs(flow: Workflow, tag: str) -> list[Row]:
    rows = []
    for role in ROLES:
        a, b = flow.values
        variants: list[tuple[str | None, Row]] = [
            (a, {}), (b, {}), (a, {}), (None, {}), ("other", {}),
            (b, {"allowed_actions": []}), (b, {"role": "visitor"}), (a, {"risk_level": "high"}),
        ]
        for value, overrides in variants:
            task = flow.request(f"{flow.name}-{tag}-{len(rows)}", value, role)
            rows.append({**task, **overrides})
    return rows


def schedule(flow: Workflow, rounds: int) -> Iterator[tuple[str, str]]:
    for i in range(rounds):
        for arm in sorted(ARMS, key=lambda a: hash_value([flow.name, i, a])):
            yield arm, f"r{i}-{arm}"


def log_static(
    db_url: str, flow: Workflow, revision: str, items: list[Row],
) -> list[str | None]:
    results = []
    with connect(db_url, write=True) as db:
        for item in items:
            job = Request.model_validate(item)
            result = static_control(flow.initial, item)
            stamp = digest(job.model_dump(mode="json"))
            db.execute(
                """INSERT INTO sim_static (run_id,role,request_digest,revision,action)
                   VALUES (?,?,?,?,?)""",
                (job.run_id, job.role, stamp, revision, result),
            )
            results.append(result)
    return results


def exercise(flow: Workflow, engine: GrowthEngine, rounds: int = 2) -> Row:
    book = flow.open(engine)
    approval = seed(book, flow)
    publication = book.activate(approval.draft, review_id=approval.review)
    db_url = f"sqlite:///{engine.database}"
    with connect(db_url, write=True) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS sim_static (
               run_id TEXT PRIMARY KEY, role TEXT NOT NULL, request_digest TEXT NOT NULL,
               revision TEXT NOT NULL, action TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"""
        )
    revision = digest(flow.initial)
    samples = []
    for arm, tag in schedule(flow, rounds):
        jobs = inputs(flow, tag)
        start = perf_counter_ns()
        if arm == "static_serial":
            actions = [log_static(db_url, flow, revision, [j])[0] for j in jobs]
        elif arm == "static_batch":
            actions = log_static(db_url, flow, revision, jobs)
        elif arm == "serial":
            actions = [book.decide(**j).action for j in jobs]
        else:
            actions = [choice.action for choice in book.decide_many(jobs)]
        duration = elapsed(start)
        audited = 0
        with connect(db_url) as db:
            for j, outcome in zip(jobs, actions, strict=True):
                if arm.startswith("static"):
                    saved = db.execute(
                        """SELECT role,request_digest,revision,action FROM sim_static
                           WHERE run_id=?""", (j["run_id"],),
                    ).fetchone()
                    expected = (j["role"], digest(Request.model_validate(j).model_dump()),
                                revision, outcome)
                    check(saved and tuple(saved) == expected, "Static receipt mismatch")
                else:
                    trace = book.trace(j["run_id"])
                    check(trace["role"] == j["role"] and trace["action"] == outcome
                          and (not outcome or trace["revision"] == publication), "Missing receipt")
                audited += 1
        samples.append({"arm": arm, "tag": tag, "actions": actions, "us": duration,
                        "audited": audited})
    withdraw(book, approval)
    check(book.decide(**inputs(flow, "after")[0]).action is None, "Stale publication")
    return {"id": flow.name, "samples": samples, "withdrawn": True}


def verify(flow: Workflow, data: Row, rounds: int = 2) -> dict[str, int]:
    check(data["id"] == flow.name and data["withdrawn"] is True, "Workflow mismatch")
    times = {key: 0 for key in ARMS}
    for (arm, tag), sample in zip(schedule(flow, rounds), data["samples"], strict=True):
        check(arm == sample["arm"] and tag == sample["tag"], "Unexpected order")
        expected = [static_control(flow.initial, j) for j in inputs(flow, tag)]
        check(sample["actions"] == expected and sample["audited"] == len(expected) == 16
              and type(sample["us"]) is int and sample["us"] > 0, "Incomplete decisions")
        times[arm] += sample["us"]
    return times


def replay(sample: Row) -> Row:
    spec = fields()
    check(sample["bank"] == BANK and sample["spec"] == hash_value(spec), "Unmatched experiment")
    totals = {arm: 0 for arm in ARMS}
    for case, row in zip(public(), sample["rows"], strict=True):
        name = case["id"]
        times = verify(plan(name, case["domain"], spec[name]), row)
        for k in totals:
            totals[k] += times[k]
    return {
        "per_arm": len(sample["rows"]) * 16 * 2, "us": totals,
        "speedup": round(totals["serial"] / totals["batch"], 3),
        "static_speedup": round(totals["static_serial"] / totals["static_batch"], 3),
        "passed": 2 * totals["batch"] <= totals["serial"],
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args()
    payload: Row
    if args.replay:
        payload = json.loads(args.replay.read_bytes())
        check(payload["summary"] == replay(payload), "Changed batch result")
    else:
        folder = fresh(args.out)
        engine = GrowthEngine(folder / "batch.db")
        spec = fields()
        rows = []
        for case in public():
            name = case["id"]
            rows.append(exercise(plan(name, case["domain"], spec[name]), engine))
            print("Completed", len(rows), "of 12", flush=True)
        payload = {"bank": BANK, "spec": hash_value(spec), "rows": rows}
        payload["summary"] = replay(payload)
        with (folder / "batches.json").open("x", encoding="utf8", newline="\n") as out:
            out.write(canonical(payload) + "\n")
        print("Capture", folder.name)
    print(canonical(payload["summary"]))


if __name__ == "__main__":
    main()
