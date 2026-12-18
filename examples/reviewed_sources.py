"""Simulate a missed document, independent review, a new recipient and source withdrawal."""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from agent_growth import ConflictError, GrowthEngine
from agent_growth.confirmations import Shortlist
from agent_growth.evidence import review_budget

# This example is restricted to redeemed cards. Use a separate scope for a purchase.
SCOPE = {"agent_id": "demo_desk", "domain": "support", "intent": "redeemed"}
SOURCES = ["policy", "payment", "card", "order", "index", "ledger"]
WORKFLOW = "demo.support.redeemed"


def original(engine: GrowthEngine) -> Shortlist:
    return engine.confirmations(**SCOPE).record(
        run_id="previous-ticket", actor="demo_a", role="intake",
        revision=hashlib.sha256(b"demo-retriever-v1").hexdigest(),
        candidates=SOURCES, shown=SOURCES[:5],
    )


def _digest(approval: str) -> str:
    return hashlib.sha256(("demo-priority-v2/" + approval).encode()).hexdigest()


def _preview(path: Path, receipt: Shortlist, current: list[str]) -> list[str]:
    # A new local recipient rechecks training permission and the validity of the evidence.
    book = GrowthEngine(path).confirmations(**SCOPE)
    available = [note for note in book.approved(receipt, authorized=current) if note.missed]
    baseline = [k for k in SOURCES if k in current][:5]
    if not available:
        return baseline
    # Illustrative host code. A document type confirmed in the same workflow gets priority.
    # This small example uses no external ranking package or automatic publication.
    promoted, = available
    revision = _digest(promoted.review_id)
    source = {"receipt": receipt, "label": promoted, "authorized": current}
    if not book.artifact_current(revision, dependencies=[source]):
        return baseline
    order = [promoted.source, *(d for d in baseline if d != promoted.source)][:5]
    # These two separate historical trials are fixtures, not evidence of improved performance.
    samples = [
        {"run_id": f"validation-{n}", "workflow": WORKFLOW, "revision": revision,
         "required": 2, "reference_hits": 1, "scores": scores, "hits": [1, 2]}
        for n, scores in enumerate(([980, 900, 400, 300, 100], [940, 880, 750, 180, 60]))
    ]
    rule = review_budget(samples)
    count = rule.preview(workflow=WORKFLOW, revision=revision, scores=[995, 910, 600, 490, 20])
    return order[:count] if count is not None else baseline


def example(database: Path) -> dict[str, Any]:
    database.parent.mkdir(parents=True, exist_ok=True)
    with database.open("xb"):
        pass  # A trial must never alter an existing database.
    engine = GrowthEngine(database)
    inbox = engine.confirmations(**SCOPE)
    receipt = original(engine)
    # All reviewers, authorizations and peer scores here are fictional.
    owner = GrowthEngine(database).confirmations(**SCOPE)
    seen = inbox.confirm(receipt, actor="demo_a", source="policy", evidence="demo-first")
    owner.approve(receipt, seen, reviewer="demo_owner", event_id="approve-visible")
    task = {"receipt": receipt, "trained_by": ["demo_b", "demo_c"],
            "model": hashlib.sha256(b"demo-peer-scores").hexdigest(),
            "scores": {"policy": 996, "ledger": 820}, "authorized": SOURCES}
    suggestion, = owner.review_queue([task])
    denied = owner.review_queue([{**task, "authorized": SOURCES[:-1]}])
    # Only the authenticated original worker can report what they actually checked.
    report = inbox.confirm(receipt, actor="demo_a", source=suggestion.source,
                           evidence="demo-audit-id")
    repeated = owner.review_queue([task])
    pending = inbox.pending(receipt)
    before = _preview(database, receipt, SOURCES)
    owner.approve(receipt, report, reviewer="demo_owner", event_id="approve-source")
    active = [v for v in owner.approved(receipt, authorized=SOURCES) if v.missed]
    label, = active
    use = {"receipt": receipt, "label": label, "authorized": SOURCES}
    artifact = owner.register_artifact(_digest(label.review_id), dependencies=[use])
    eligible = inbox.artifact_current(artifact, dependencies=[use])
    permission = inbox.artifact_current(
        artifact, dependencies=[{**use, "authorized": SOURCES[:-1]}],
    )
    reviewed = _preview(database, receipt, SOURCES)
    restricted = _preview(database, receipt, SOURCES[:-1])
    engine.review(
        event_id="withdraw-source", reviewer="demo_owner", object_type="cognition",
        object_id=report.cognition_id, decision="quarantine",
    )
    return {
        "simulation": True, "pending": len(pending), "matched": len(active),
        "suggested_for_review": suggestion.source, "without_permission": len(denied),
        "repeat_suggestions": len(repeated),
        "before": before, "reviewed": reviewed, "restricted": restricted,
        "artifact": artifact, "artifact_allowed": eligible, "after_permission_loss": permission,
        "after_withdrawal": inbox.artifact_current(artifact, dependencies=[use]),
        "affected_artifacts": list(owner.affected_artifacts(report.cognition_id)),
        "revoked": _preview(database, receipt, SOURCES),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="A new SQLite file for this example.")
    args = parser.parse_args()
    try:
        print(json.dumps(example(args.database), indent=2))
    except FileExistsError:
        parser.error("Use a new database file.")
    except (OSError, ConflictError, RuntimeError, ValueError):
        parser.error("Could not complete the simulated review. Check the trial setup.")


if __name__ == "__main__":
    main()
