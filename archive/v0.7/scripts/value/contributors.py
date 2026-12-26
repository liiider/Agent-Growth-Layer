"""Collect corrections in a fresh simulated owner session, including a late disagreement."""

import argparse
import json
from pathlib import Path

from agent_growth import ConflictError, GrowthEngine, StandardBook

from benchmark.protocol import canonical, check, hash_value
from scripts.value.decisions import BANK, Row, public
from scripts.value.strong import fields
from scripts.value.team import CHANGE, ROLES, Pending, Workflow, fresh, plan, seed, withdraw
from server.models.standard import ChangeSet


def report(book: StandardBook) -> ChangeSet:
    result = book.pending_changes()
    if result is None:
        raise ValueError("Expected a live publication")
    return result


def simulate_review(book: StandardBook, flow: Workflow, version: str) -> Pending:
    candidate = book.propose_changes(event_id=version + "-draft", report=report(book))
    contract = [
        {"value": state, "expected": action,
         "evidence": hash_value(["controls", flow.name, version, state])}
        for state, action in [*sorted(flow.next_table.items()), (None, None)]
    ]
    exam = book.examine(candidate, event_id=version + "-exam", cases=contract)
    check(exam["passed"] and exam["new_status"] == "needs_review", "Exam failed")
    approval = book.approve(
        candidate, reviewer="sim_owner", event_id=version + "-approval", exam_id=exam["exam_id"],
    )
    return Pending(candidate, exam["exam_id"], approval)


def exercise(flow: Workflow, engine: GrowthEngine) -> Row:
    source = flow.open(engine)
    first = seed(source, flow)
    revision = source.activate(first.draft, review_id=first.review)
    early, changed = flow.values
    before = [source.decide(**flow.request(f"initial-{i}", v)).action
              for i, v in enumerate(flow.values)]
    for i, role in enumerate(ROLES):
        reader = flow.open(GrowthEngine(engine.database))
        job = flow.request("incident-" + role, changed, role)
        reader.decide(**job)
        for attempt in range(2 if i == 0 else 1):
            reader.correct(event_id=f"report-{role}-{attempt}", request=job,
                           correction=CHANGE, evidence=f"proof-{role}-{attempt}")
    owner = flow.open(GrowthEngine(engine.database))
    pending = simulate_review(owner, flow, "v2")
    late = flow.request("late", changed)
    late["actor"] = "sim_challenger"
    late["allowed_actions"].append("independent_review")
    source.decide(**late)
    source.correct(event_id="challenge", request=late, correction="independent_review",
                   evidence="late-incident")
    contested = report(owner)
    try:
        owner.activate(pending.draft, review_id=pending.review, previous=revision)
    except ConflictError:
        blocked = True
    else:
        raise RuntimeError("Unexpected publication during a dispute")
    during = source.decide(**flow.request("during", changed)).action
    # Explicit test identity and a fabricated adjudication. No assertion about real users.
    contrary, = [c for c in contested.changes if c.proposed == "independent_review"]
    decision = engine.review(
        object_type="cognition", object_id=contrary.sources[0], event_id="simulation",
        decision="quarantine", reviewer="sim_owner", notes="Simulated invalid counterexample.",
    )
    fresh_owner = flow.open(GrowthEngine(engine.database))
    updated = simulate_review(fresh_owner, flow, "v3")
    new_revision = fresh_owner.activate(
        updated.draft, review_id=updated.review, previous=revision,
    )
    check(not report(source).changes, "Old feedback was applied to a new publication")
    after = [source.decide(**flow.request(f"later-{i}", v)).action
             for i, v in enumerate((early, changed))]
    trace = source.trace("later-1")
    withdraw(fresh_owner, updated)
    stopped = source.decide(**flow.request("withdrawn", changed)).action is None
    return {
        "id": flow.name, "before": before, "after": after, "during": during,
        "blocked": blocked, "withdrawn": stopped, "corrected_runs": trace["corrected_runs"],
        "reports": contested.model_dump(mode="json"), "quarantine": decision["review_id"],
        "initial": first.witness(), "contested": pending.witness(), "next": updated.witness(),
        "current_revision": new_revision, "audit": trace,
    }


def verify(flow: Workflow, row: Row) -> dict[str, int]:
    check(row["id"] == flow.name and row["blocked"] is True and row["withdrawn"] is True,
          "Unsafe transition or wrong workflow")
    seen = ChangeSet.model_validate(row["reports"])
    check(seen.conflicted and len(seen.changes) == 2
          and seen.revision == row["initial"]["revision"], "Unresolved conflict missing")
    original, changed = flow.values
    support, = [r for r in seen.changes if r.proposed == CHANGE]
    check(support.submissions == 3 and support.workers == 2 and support.roles == ROLES
          and len(support.sources) == 2 and support.value == changed, "Duplicate votes")
    check(row["before"] == [flow.initial[original], flow.initial[changed]]
          and row["during"] == flow.initial[changed]
          and row["after"] == [flow.initial[original], CHANGE], "Regression at handover")
    next_record = row["next"]
    check(row["current_revision"] == next_record["revision"]
          and all(row["audit"][k] == v for k, v in next_record.items())
          and row["corrected_runs"] == ["incident-intake", "incident-quality"]
          and row["corrected_runs"] == next_record["corrected_runs"]
          and set(next_record["sources"]) == {row["initial"]["sources"][0], *support.sources}
          and row["contested"]["review_id"] != next_record["review_id"] and bool(row["quarantine"]),
          "Wrong publication or audit")
    return {
        "reports": sum(r.submissions for r in seen.changes),
        "unique_jobs": sum(len(r.sources) for r in seen.changes),
        "preserved": 1, "corrected": 1, "conflicts_blocked": 1, "unexpected": 0,
    }


def replay(payload: Row) -> Row:
    cases, spec = public(), fields()
    check(payload["bank"] == BANK and payload["spec"] == hash_value(spec), "Changed inputs")
    rows = [verify(plan(c["id"], c["domain"], spec[c["id"]]), record)
            for c, record in zip(cases, payload["rows"], strict=True)]
    return {k: sum(r[k] for r in rows) for k in rows[0]}


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args()
    sample: Row
    if args.replay:
        sample = json.loads(args.replay.read_bytes())
    else:
        folder = fresh(args.out)
        print("Capture", folder.name, flush=True)
        engine = GrowthEngine(folder / "contributors.db")
        spec = fields()
        rows = []
        for case in public():
            name = case["id"]
            rows.append(exercise(plan(name, case["domain"], spec[name]), engine))
            print("Completed", len(rows), "of 12", flush=True)
        sample = {"bank": BANK, "spec": hash_value(spec), "rows": rows}
        sample["summary"] = replay(sample)
        with (folder / "contributors.json").open("x", encoding="utf8", newline="\n") as out:
            out.write(canonical(sample) + "\n")
    result = replay(sample)
    check(sample["summary"] == result, "Contributor replay failed")
    print(canonical(result))


if __name__ == "__main__":
    main()
