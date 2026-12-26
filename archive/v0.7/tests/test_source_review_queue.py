from typing import Any

import pytest
from agent_growth import ConflictError, GrowthEngine

SCOPE = {"agent_id": "app", "domain": "returns", "intent": "lookup"}


def cases(engine, count=2, *, review=True) -> list[dict[str, Any]]:
    book = engine.confirmations(**SCOPE)
    records = []
    for i in range(count):
        receipt = book.record(
            run_id=f"history-{i}", actor=f"member_{i}", role="agent",
            candidates=["two", "one", "other", "seen"], shown=["seen"], revision="a" * 64,
        )
        note = book.confirm(receipt, actor=receipt.actor, source="seen", evidence=f"seen-{i}")
        if review:
            book.approve(receipt, note, reviewer="manager", event_id=f"accept-{i}")
        records.append({
            "receipt": receipt, "authorized": ["seen", "two", "one"],
            "trained_by": ["member_a", "member_b"], "model": "b" * 64,
            "scores": {"seen": 1000, "other": 999, "two": 50 + i, "one": 50},
        })
    return records


def test_respects_budget_permissions_and_stable_items_without_creating_feedback(tmp_path):
    path = tmp_path / "demo.db"
    history = cases(GrowthEngine(path))
    book = GrowthEngine(path).confirmations(**SCOPE)
    ranked = book.review_queue(history)
    assert ranked == book.review_queue(history[::-1])
    assert [(v.run_id, v.actor, v.source, v.score) for v in ranked] == [
        ("history-1", "member_1", "two", 51), ("history-0", "member_0", "one", 50),
    ]
    assert book.review_queue(history, limit=1) == ranked[:1]
    assert ranked[0].model == "b" * 64 and ranked[0].role == "agent"
    assert not book.pending(history[0]["receipt"])
    assert book.review_queue([{**v, "authorized": []} for v in history]) == ()
    assert book.review_queue([{**v, "authorized": ["one"]} for v in history]) == ()
    assert book.review_queue([{**v, "authorized": ["seen"]} for v in history]) == ()
    assert all(v.source == "other" for v in book.review_queue([
        {**v, "authorized": ["other", "seen"]} for v in history
    ]))
    assert book.review_queue([]) == ()


def test_unreviewed_revoked_already_pending_or_already_accepted_are_not_suggested(tmp_path):
    engine = GrowthEngine(tmp_path / "skip.db")
    history = cases(engine, review=False)
    book = engine.confirmations(**SCOPE)
    assert not book.review_queue(history)
    for i, row in enumerate(history):
        receipt = row["receipt"]
        pending, = book.pending(receipt)
        book.approve(receipt, pending, reviewer="manager", event_id=f"ok-{i}")
    one, two = (v["receipt"] for v in history)
    assert len(book.review_queue(history)) == 2
    report = book.confirm(one, actor=one.actor, source="two", evidence="extra")
    assert [v.run_id for v in book.review_queue(history)] == [two.run_id]
    book.approve(one, report, reviewer="other", event_id="new")
    assert [v.run_id for v in book.review_queue(history)] == [two.run_id]
    old, = book.approved(two, authorized=["seen"])
    engine.review(object_type="cognition", object_id=old.cognition_id, reviewer="manager",
                  decision="quarantine", event_id="stop")
    assert not book.review_queue(history)


def test_reject_foreign_repeated_or_partially_forged_shortlists_and_self_training(tmp_path):
    engine = GrowthEngine(tmp_path / "validate.db")
    history = cases(engine)
    book = engine.confirmations(**SCOPE)
    first = history[0]
    for bad in ({"scores": {"new": 2}}, {"scores": {"one": True}}, {"scores": {"one": 1001}},
                {"model": "wrong"}, {"trained_by": ["member_0", "member_a"]},
                {"trained_by": []}, {"trained_by": ["member_b", "member_b"]}):
        with pytest.raises(ValueError):
            book.review_queue([{**first, **bad}])
    with pytest.raises(ValueError):
        book.review_queue([first, first])
    for limit in (False, 0, -1):
        with pytest.raises(ValueError):
            book.review_queue(history, limit=limit)
    forged = first["receipt"].model_copy(update={"shown": ("one",)})
    with pytest.raises(ConflictError):
        book.review_queue([{**first, "receipt": forged}])
    with pytest.raises(ConflictError):
        engine.confirmations(**{**SCOPE, "domain": "other"}).review_queue(history)
    changed = first["receipt"].model_copy(update={"revision": "c" * 64})
    with pytest.raises(ValueError):
        book.review_queue([{**first, "receipt": changed}, history[1]])
