"""Run a simulated refund handover. All identifiers and approvals are test fixtures."""

import argparse
import json
from pathlib import Path
from typing import Any

from agent_growth import ConflictError, GrowthEngine, StandardBook
from agent_growth.standards import Proposal

SCOPE = {"agent_id": "demo_desk", "domain": "support", "intent": "gift_card"}
ACTIONS = ["check_ledger", "check_payment", "route_to_specialist"]


def _simulated_review(
    book: StandardBook, draft: Proposal, round_id: str, expected: str,
) -> str:
    # Synthetic contract examples. A production host supplies independent evidence and
    # records the owner's explicit decision through a separate authenticated workflow.
    tests = [
        {"value": value, "expected": action, "role": role,
         "evidence": f"{round_id}-{role}-{label}"}
        for role in draft.roles
        for value, action, label in (("redeemed", expected, "mixed"),
                                     ("purchase_only", "check_payment", "card"),
                                     (None, None, "absent"))
    ]
    exam = book.examine(draft, event_id=round_id + "-exam", cases=tests)
    if not exam["passed"] or exam["new_status"] != "needs_review":
        raise RuntimeError("The example did not pass the contract.")
    return book.approve(
        draft, event_id=round_id + "-review", reviewer="demo_owner", exam_id=exam["exam_id"],
    )


def example(database: Path) -> dict[str, Any]:
    database.parent.mkdir(parents=True, exist_ok=True)
    with database.open("xb"):
        pass  # Exclusively reserve a new file. Never use an existing team's store.
    owner = GrowthEngine(database).standards(**SCOPE)
    ids = [
        owner.contribute(
            event_id="used", contributor="demo_a", field="payment", value="redeemed",
            observed="check_payment", correction="check_ledger", evidence="sim-receipt-a",
        ),
        owner.contribute(
            event_id="bought", contributor="demo_b", field="payment", value="purchase_only",
            observed="check_ledger", correction="check_payment", evidence="sim-receipt-b",
        ),
    ]
    draft = owner.propose(event_id="initial", cognition_ids=ids, roles=["intake", "quality"],
                          require_role_exams=True)
    review = _simulated_review(owner, draft, "v1", "check_ledger")
    original = owner.activate(draft, review_id=review)

    incoming = GrowthEngine(database).standards(**SCOPE)
    request: dict[str, Any] = {
        "run_id": "refund-1", "actor": "demo_c", "role": "intake",
        "allowed_actions": ACTIONS,
    }
    need = incoming.required_fact(**request)
    # Check the caller's source permissions independently, before fetching this field.
    if not need or need.field != "payment":
        raise RuntimeError("No permitted field.")
    job: dict[str, Any] = {**request, "facts": {need.field: "redeemed"}}
    first = incoming.decide(**job, expected_revision=need.revision)
    # The organization now wants a specialist to check a redeemed balance.
    incoming.correct(
        event_id="handover", request=job, evidence="sim-new-case",
        correction="route_to_specialist",
    )
    report = owner.pending_changes()
    if not report or report.conflicted:
        raise RuntimeError("A clear change was expected.")
    revised = owner.propose_changes(event_id="revised", report=report)
    before = incoming.decide(**{**job, "run_id": "waiting"})
    late = {**request, "run_id": "waiting-for-evidence"}
    earlier = incoming.required_fact(**late)
    if not earlier or earlier.field != "payment":
        raise RuntimeError("No permitted field.")
    second = _simulated_review(owner, revised, "v2", "route_to_specialist")
    current = owner.activate(revised, review_id=second, previous=original)
    try:
        incoming.decide(**late, facts={"payment": "redeemed"}, expected_revision=earlier.revision)
    except ConflictError:
        stale_blocked = True  # Stop here. A new attempt needs a fresh authorization check.
    else:
        raise RuntimeError("An out-of-date request was accepted.")

    next_job: dict[str, Any] = {
        **job, "actor": "demo_d", "role": "quality", "run_id": "refund-2",
    }
    other = GrowthEngine(database).standards(**SCOPE)
    after, exception, unknown = other.decide_many([
        next_job,
        {**next_job, "run_id": "only", "facts": {"payment": "purchase_only"}},
        {**next_job, "run_id": "missing", "facts": {}},
    ], expected_revision=current)
    # The owner has confirmed that a reference used only by the quality exam was lost.
    reference = "v2-quality-mixed"
    owner.withdraw_evidence(
        reference, event_id="confirmed-loss", reviewer="demo_owner", reason="source_unavailable",
    )
    impact = owner.evidence_impact(reference)
    use, = impact.uses
    stopped = incoming.decide(**{**job, "run_id": "after-loss"})
    if (use.revision != current or use.kind != "exam" or not impact.withdrawal
            or stopped.reason != "unavailable"):
        raise RuntimeError("Withdrawn exam did not block the dependent version.")
    owner.engine.review(
        event_id="stop", reviewer="demo_owner", object_type="skill", decision="quarantine",
        object_id=revised.skill_id, skill_version=revised.version, notes="End of simulation.",
    )
    withdrawn = other.decide(**{**next_job, "run_id": "after"})
    affected = owner.receipts(current)
    return {
        "simulation": True, "original_revision": original, "next_revision": current,
        "requested_field": need.field, "stale_blocked": stale_blocked,
        "lost_exam_role": use.role, "evidence_stopped": stopped.action is None,
        "first": first.action, "before_review": before.action, "after_review": after.action,
        "exception": exception.action, "unknown": unknown.action, "withdrawn": withdrawn.action,
        "corrected_runs": owner.trace("refund-2")["corrected_runs"],
        "suggestions_to_review": [r.run_id for r in affected.items if r.reason == "matched"],
        "without_suggestion": [r.run_id for r in affected.items if r.reason == "unknown"],
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("database", type=Path, help="A new SQLite file for this simulation only")
    args = cli.parse_args()
    try:
        print(json.dumps(example(args.database), indent=2))
    except FileExistsError:
        cli.error("Choose a new database path. Existing files cannot be used.")
    except (OSError, ConflictError, RuntimeError, ValueError):
        cli.error("Simulation failed. Inspect the trial setup and use a new file.")


if __name__ == "__main__":
    main()
