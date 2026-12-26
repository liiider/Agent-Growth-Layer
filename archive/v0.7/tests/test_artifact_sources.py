import sqlite3
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from agent_growth import ConflictError, GrowthEngine

SCOPE = {"agent_id": "app", "domain": "care", "intent": "payments"}
REV = "b" * 64


def approved(engine, index) -> dict[str, Any]:
    book = engine.confirmations(**SCOPE)
    item = book.record(
        run_id=f"task-{index}", actor=f"sim_{index}", role="intake", revision="a" * 64,
        candidates=["alpha", "beta", "gamma"], shown=["alpha"],
    )
    report = book.confirm(item, actor=item.actor, source="beta", evidence=f"proof-{index}")
    book.approve(item, report, reviewer="sim_reviewer", event_id=f"review-{index}")
    label, = book.approved(item, authorized=["beta"])
    return {"receipt": item, "label": label, "authorized": ["beta"]}


def test_model_dependencies_survive_restart_and_are_immutable_and_individually_revocable(tmp_path):
    path = tmp_path / "scope.db"
    engine = GrowthEngine(path)
    inbox = engine.confirmations(**SCOPE)
    first, other = approved(engine, 1), approved(engine, 2)
    uses = [first, other]
    assert not inbox.artifact_current(REV, dependencies=uses)
    assert inbox.register_artifact(REV, dependencies=uses) == REV
    assert inbox.register_artifact(REV, dependencies=uses[::-1]) == REV
    assert inbox.register_artifact("c" * 64, dependencies=[other]) == "c" * 64
    owner = GrowthEngine(path).confirmations(**SCOPE)
    changed = [{**first, "authorized": ["alpha", "beta"]}, other]
    assert owner.artifact_current(REV, dependencies=changed)
    assert not owner.artifact_current(REV, dependencies=[other])
    revoked = [{**first, "authorized": ["alpha"]}, other]
    assert not owner.artifact_current(REV, dependencies=revoked)
    with pytest.raises(ConflictError):
        owner.register_artifact("e" * 64, dependencies=revoked)
    with pytest.raises(ConflictError):
        owner.register_artifact(REV, dependencies=[other])
    source = first["label"].cognition_id
    engine.review(object_type="cognition", object_id=source, decision="quarantine",
                  reviewer="sim_reviewer", event_id="withdraw")
    assert not inbox.artifact_current(REV, dependencies=uses)
    assert owner.artifact_current("c" * 64, dependencies=[other])
    assert owner.affected_artifacts(source) == (REV,)
    assert owner.affected_artifacts(other["label"].cognition_id) == (REV, "c" * 64)
    with pytest.raises(ConflictError):
        inbox.register_artifact(REV, dependencies=uses)
    with sqlite3.connect(path) as db:
        persisted = db.execute("SELECT * FROM artifact_sources").fetchall()
    assert len(persisted) == 3
    assert all(secret not in str(persisted) for secret in ("beta", "alpha", "proof-", "sim_"))


def test_cannot_rebind_proof_switch_scope_or_publish_partial_model(tmp_path):
    engine = GrowthEngine(tmp_path / "other.db")
    inbox = engine.confirmations(**SCOPE)
    first, other = approved(engine, 1), approved(engine, 2)
    for bad in ([], [first, first], [{**first, "unexpected": True}]):
        with pytest.raises(ValueError):
            inbox.register_artifact(REV, dependencies=bad)
    with pytest.raises(ValueError):
        inbox.artifact_current("latest", dependencies=[first])
    mismatched = {**first, "receipt": other["receipt"]}
    for inputs in ([other, mismatched], [{**first, "label": other["label"]}]):
        with pytest.raises(ConflictError):
            inbox.register_artifact(REV, dependencies=inputs)
    assert not inbox.affected_artifacts(other["label"].cognition_id)
    assert inbox.register_artifact(REV, dependencies=[first]) == REV
    foreign = engine.confirmations(**{**SCOPE, "intent": "shipping"})
    assert not foreign.affected_artifacts(first["label"].cognition_id)
    assert not foreign.artifact_current(REV, dependencies=[first])
    with pytest.raises(ConflictError):
        foreign.register_artifact(REV, dependencies=[first])
    forged = first["label"].model_copy(update={"review_id": "unknown"})
    assert not inbox.artifact_current(REV, dependencies=[{**first, "label": forged}])
    with pytest.raises(ConflictError):
        inbox.register_artifact("f" * 64, dependencies=[{**first, "label": forged}])
    with pytest.raises(ValueError):
        inbox.affected_artifacts("not an identifier")


def test_concurrent_model_registration_cannot_overwrite_the_winners_sources(tmp_path):
    path = tmp_path / "concurrent.db"
    engine = GrowthEngine(path)
    one, two = approved(engine, 1), approved(engine, 2)
    inbox = engine.confirmations(**SCOPE)

    def bind(use):
        try:
            return inbox.register_artifact(REV, dependencies=[use])
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        observed = list(pool.map(bind, (one, two)))
    assert observed.count(REV) == observed.count(None) == 1
    assert [inbox.artifact_current(REV, dependencies=[u]) for u in (one, two)] == [
        r is not None for r in observed
    ]
