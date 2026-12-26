import sqlite3

import pytest
from agent_growth import ConflictError, GrowthEngine, NotFoundError

SCOPE = {"agent_id": "support", "domain": "shop", "intent": "returns"}
LIST = {
    "run_id": "case-123", "actor": "alice", "role": "intake", "revision": "a" * 64,
    "candidates": ["order", "card", "ledger"], "shown": ["card", "order"],
}


def test_recipient_can_report_an_omission_once_but_not_train_without_review(tmp_path):
    path = tmp_path / "feedback.db"
    inbox = GrowthEngine(path).confirmations(**SCOPE)
    receipt = inbox.record(**LIST)
    draft = inbox.confirm(receipt, actor="alice", source="ledger", evidence="execution-101")
    assert draft == inbox.confirm(receipt, actor="alice", source="ledger", evidence="execution-101")
    assert inbox.record(**LIST) == receipt
    assert draft.missed and draft.source == "ledger"
    with pytest.raises(ConflictError):
        inbox.confirm(receipt, actor="alice", source="ledger", evidence="different-proof")
    owner = GrowthEngine(path).confirmations(**SCOPE)
    assert owner.pending(receipt) == (draft,)
    assert not owner.approved(receipt, authorized=["ledger"])
    with pytest.raises(ConflictError):
        owner.approve(receipt, draft, reviewer="alice", event_id="self")
    review = owner.approve(receipt, draft, reviewer="boss", event_id="approved")
    assert owner.approve(receipt, draft, reviewer="boss", event_id="approved") == review
    assert owner.pending(receipt) == ()
    assert not owner.approved(receipt, authorized=["order"])
    assert not owner.approved(receipt, authorized=[])
    checked = owner.approved(receipt, authorized=["ledger"])
    assert len(checked) == 1
    assert checked[0].source == "ledger" and checked[0].review_id == review
    assert checked[0].cognition_id == draft.cognition_id and checked[0].missed
    visible = inbox.confirm(receipt, actor="alice", source="order", evidence="execution-102")
    assert not visible.missed and owner.pending(receipt) == (visible,)
    engine = GrowthEngine(path)
    engine.review(object_type="cognition", object_id=draft.cognition_id,
                  decision="quarantine", reviewer="boss", event_id="stop")
    assert not owner.approved(receipt, authorized=["order", "ledger"])


def test_cannot_invent_candidates_relabel_actor_change_scope_or_reuse_a_run(tmp_path):
    engine = GrowthEngine(tmp_path / "scope.db")
    inbox = engine.confirmations(**SCOPE)
    receipt = inbox.record(**LIST)
    with pytest.raises(ConflictError):
        inbox.record(**{**LIST, "revision": "b" * 64})
    with pytest.raises(ConflictError):
        inbox.confirm(receipt, actor="bob", source="ledger", evidence="proof")
    with pytest.raises(ConflictError):
        inbox.confirm(receipt, actor="alice", source="another-project", evidence="proof")
    with pytest.raises(ConflictError):
        inbox.confirm(receipt.model_copy(update={"shown": ("ledger",)}),
                      actor="alice", source="ledger", evidence="proof")
    with pytest.raises(NotFoundError):
        inbox.pending(receipt.model_copy(update={"run_id": "unknown"}))
    wrong = engine.confirmations(**{**SCOPE, "agent_id": "unrelated"})
    with pytest.raises(ConflictError):
        wrong.pending(receipt)
    for bad in ({"candidates": ["order"]}, {"shown": ["card", "card"]},
                {"candidates": ["order", "order", "card"]}, {"shown": {"card"}},
                {"role": "?"}, {"revision": ""}, {"candidates": ["x"] * 257},
                {"shown": ["z"]}, {"risk_level": "high"}):
        with pytest.raises(ValueError):
            inbox.record(**{**LIST, **bad})


@pytest.mark.parametrize("strategy", ["recency", "bm25"])
def test_generic_approval_does_not_authorize_training_and_labels_never_enter_prompts(
    tmp_path, strategy,
):
    path = tmp_path / "app.db"
    engine = GrowthEngine(path, retrieval_strategy=strategy)
    inbox = engine.confirmations(**SCOPE)
    item = inbox.record(**LIST)
    draft = inbox.confirm(item, actor="alice", source="ledger", evidence="test-run")
    other = inbox.record(**{**LIST, "run_id": "another"})
    with pytest.raises(ConflictError):
        inbox.approve(other, draft, reviewer="owner", event_id="substitute")
    with pytest.raises(ConflictError):
        inbox.approve(item, draft.model_copy(update={"missed": False}),
                      reviewer="owner", event_id="tampered")
    result = engine.guide(**SCOPE, risk_level="medium", context={"message": "ledger"})
    assert draft.cognition_id not in {r["id"] for r in result.rules}
    assert "ledger" not in result.to_prompt()
    engine.review(object_type="cognition", object_id=draft.cognition_id,
                  decision="approve", reviewer="user", event_id="unsigned")
    assert not inbox.approved(item, authorized=["ledger"])


@pytest.mark.parametrize("reviewer", ["alice", "Alice", "alice ", "Case Reviewer"])
def test_stored_reviews_require_a_distinct_canonical_worker_id(tmp_path, reviewer):
    path = tmp_path / "reviewer.db"
    engine = GrowthEngine(path)
    inbox = engine.confirmations(**SCOPE)
    item = inbox.record(**LIST)
    report = inbox.confirm(item, actor="alice", source="card", evidence="job")
    engine.review(
        object_type="cognition", object_id=report.cognition_id, decision="approve",
        reviewer=reviewer, event_id="legacy", metadata=report.approval,
    )
    owner = GrowthEngine(path).confirmations(**SCOPE)
    assert owner.approved(item, authorized=["card"]) == ()
    assert owner.review_queue([{
        "receipt": item, "trained_by": ["bob"], "model": "b" * 64,
        "authorized": ["card", "ledger"], "scores": {"ledger": 997},
    }]) == ()


def test_recheck_current_origin_evidence_and_not_just_the_cached_approval(tmp_path):
    path = tmp_path / "app.db"
    engine = GrowthEngine(path)
    inbox = engine.confirmations(**SCOPE)
    item = inbox.record(**LIST)
    draft = inbox.confirm(item, actor="alice", source="ledger", evidence="test-run")
    inbox.approve(item, draft, reviewer="owner", event_id="sign")
    with sqlite3.connect(path) as db:
        db.execute("UPDATE experiences SET execution_refs = ? WHERE id = "
                   "(SELECT experience_id FROM cognitions WHERE id=?)",
                   ('["other"]', draft.cognition_id))
    with pytest.raises(ConflictError):
        inbox.approved(item, authorized=["ledger"])


def test_receipt_fingerprint_is_an_exact_scoped_lookup_and_remains_bound_to_the_origin(tmp_path):
    path = tmp_path / "identity.db"
    engine = GrowthEngine(path)
    book = engine.confirmations(**SCOPE)
    item = book.record(**LIST)
    report = book.confirm(item, actor="alice", source="card", evidence="origin")
    book.approve(item, report, reviewer="bob", event_id="ok")
    other = book.record(**{**LIST, "run_id": "second"})
    draft = book.confirm(other, actor="alice", source="card", evidence="another")
    assert book.pending(other) == (draft,)
    assert book.approved(item, authorized=["card"])[0].cognition_id == report.cognition_id
    with sqlite3.connect(path) as db:
        db.execute("UPDATE experiences SET user_input=? WHERE user_input=?",
                   (item.fingerprint + "0", item.fingerprint))
    # The metadata still contains the original text. Partial matches are not valid identity.
    assert book.approved(item, authorized=["card"]) == ()
    assert book.pending(other) == (draft,)


def test_opening_an_inbox_adds_only_a_scoped_partial_source_index(tmp_path):
    path = tmp_path / "first-use.db"
    engine = GrowthEngine(path)

    def columns():
        with sqlite3.connect(path) as db:
            names = {r[1]: r[4] for r in db.execute("PRAGMA index_list('experiences')")}
            if "source_receipt_lookup" not in names:
                return []
            assert names["source_receipt_lookup"] == 1
            return [r[2] for r in db.execute("PRAGMA index_info('source_receipt_lookup')")]

    assert not columns()
    engine.confirmations(**SCOPE)
    assert columns() == ["agent_id", "domain", "intent", "user_input"]
    engine.confirmations(**SCOPE)
    assert columns() == ["agent_id", "domain", "intent", "user_input"]
