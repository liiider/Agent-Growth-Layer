"""A host can revoke an execution, including one used only for an independent exam."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import pytest
from agent_growth import ConflictError, NotFoundError
from test_standard_roles import publish, query, role_draft, role_tests
from test_standards import (
    PERMISSIONS,
    active_report,
    approve,
    decide,
    draft_of,
    examine,
    give_feedback,
    install,
    observations,
    open_book,
)


def withdraw(book, evidence, *, event_id="hold", **overrides):
    args = dict(event_id=event_id, reviewer="owner", reason="source_unavailable")
    return book.withdraw_evidence(evidence, **{**args, **overrides})


@pytest.mark.parametrize(("evidence", "kind", "role"), [
    ("verified-0", "teaching", None),
    ("quality-check2", "exam", "quality"),
    ("receive-check3", "exam", "receive"),
])
def test_loss_of_one_reference_blocks_the_published_standard(tmp_path, evidence, kind, role):
    path = tmp_path / "shift.db"
    book = open_book(path)
    active, exam_id = publish(book)
    previous = decide(book)
    assert previous.action == "queue"
    before = book.trace("job")
    page = book.receipts(active.revision)
    context = query(run_id="late")
    needed = book.required_fact(**context)
    report = book.evidence_impact(evidence)
    assert report.withdrawal is None
    item, = report.uses
    assert (item.revision, item.skill_id, item.exam_id) == (
        active.revision, active.skill_id, exam_id,
    )
    assert (item.kind, item.role, item.latest) == (kind, role, True)
    assert not book.evidence_impact(evidence + "x").uses

    hold = withdraw(book, evidence)
    assert hold.evidence == evidence and hold.reviewer == "owner"
    assert hold.event_id == "hold" and hold.reason == "source_unavailable" and hold.created_at
    reader = open_book(path)
    assert withdraw(reader, evidence) == hold
    after = reader.evidence_impact(evidence)
    assert after.uses == report.uses and after.withdrawal == hold
    for worker in PERMISSIONS:
        assert reader.required_fact(**query(role=worker)) is None
        assert decide(reader, worker, role=worker).reason == "unavailable"
    with pytest.raises(ConflictError):
        reader.decide(**context, facts={"stage": "sent"}, expected_revision=needed.revision)
    with pytest.raises(NotFoundError):
        reader.trace("late")
    with pytest.raises(ConflictError):
        decide(reader)
    with pytest.raises(ConflictError):
        reader.activate(active, review_id=before["review_id"], previous=active.revision)
    assert reader.trace("job") == before
    assert reader.receipts(active.revision) == page


def test_withdrawal_follows_evidence_across_all_publications_in_one_scope(tmp_path):
    path = tmp_path / "versions.db"
    book = open_book(path)
    a, _ = install(book)
    assert decide(book).action == "queue"
    b, _ = install(book, "2", "hold", previous=a.revision)
    assert decide(book, "two").action == "hold"
    other = open_book(path, intent="another")
    install(other)
    assert len(book.evidence_impact("check1").uses) == 2
    old = withdraw(book, "verified-0")
    assert not book.evidence_impact(old.evidence).uses[0].latest
    assert decide(book, "three").action == "hold"
    withdraw(book, "check1", event_id="different")
    assert decide(book, "four").reason == "unavailable"
    assert decide(other).action == "queue"
    assert other.evidence_impact("check1").withdrawal is None
    uses = book.evidence_impact("check1").uses
    assert [(v.revision, v.kind, v.role, v.latest) for v in uses] == [
        (b.revision, "exam", None, True), (a.revision, "exam", None, False),
    ]
    assert book.trace("job")["revision"] == a.revision
    assert book.trace("two")["revision"] == b.revision
    c, _ = publish(book, "replacement", previous=b.revision)
    assert decide(book, "new").revision == c.revision
    assert not any(v.latest for v in book.evidence_impact("check1").uses)


def test_withdrawn_evidence_cannot_be_recycled_in_a_new_exam_or_proposal(tmp_path):
    book = open_book(tmp_path / "early.db")
    ids = observations(book)
    withdraw(book, "verified-0")
    with pytest.raises(ConflictError):
        book.propose(roles=PERMISSIONS, cognition_ids=ids, event_id="reuse")
    draft = role_draft(book, "new")
    withdraw(book, "quality-check2", event_id="exam-loss")
    with pytest.raises(ConflictError):
        book.examine(draft, event_id="attempt", cases=role_tests())
    assert not book.evidence_impact("quality-check2").uses


@pytest.mark.parametrize("stage", ["exam", "review"])
def test_withdrawal_after_passing_and_before_activation(tmp_path, stage):
    book = open_book(tmp_path / "pending.db")
    draft = draft_of(book)
    exam_id = examine(book, draft)
    if stage == "exam":
        withdraw(book, "check3")
        with pytest.raises(ConflictError):
            approve(book, draft, exam_id)
    else:
        review = approve(book, draft, exam_id)
        withdraw(book, "check3")
        with pytest.raises(ConflictError):
            book.activate(draft, review_id=review)
    assert decide(book).action is None


def test_withdrawal_has_one_owner_and_one_scoped_event(tmp_path):
    book = open_book(tmp_path / "owner.db")
    install(book)
    with ThreadPoolExecutor(max_workers=3) as pool:
        entries = list(pool.map(lambda _: withdraw(book, "check2"), range(6)))
    assert len(set(entries)) == 1
    with pytest.raises(ConflictError):
        withdraw(book, "another")
    with pytest.raises(ConflictError):
        withdraw(book, "check2", event_id="repeat")
    with pytest.raises(ConflictError):
        withdraw(book, "check2", reviewer="changed")
    with pytest.raises(ConflictError):
        withdraw(book, "check1", event_id="proposal")
    for bad in (None, "", "bad input", ["id"], 1):
        with pytest.raises(ValueError):
            withdraw(book, bad, event_id="invalid")
        with pytest.raises(ValueError):
            book.evidence_impact(bad)
        for key in ("reviewer", "event_id", "reason"):
            with pytest.raises(ValueError):
                withdraw(book, "fresh", **{key: bad})
    assert book.evidence_impact("fresh").withdrawal is None


def test_withdrawn_correction_no_longer_counts_or_blocks_another_report(tmp_path):
    book = open_book(tmp_path / "correction.db")
    install(book)
    request, _ = give_feedback(book, "one", "sam", "receive")
    _, retained = give_feedback(book, "two", "jo", "quality", "check")
    old = active_report(book)
    assert old.conflicted
    withdraw(book, "proof-one")
    remaining = active_report(book)
    assert not remaining.conflicted and remaining.changes[0].sources == (retained,)
    with pytest.raises(ConflictError):
        book.propose_changes(event_id="stale", report=old)
    with pytest.raises(ConflictError):
        book.correct(event_id="retry", request=request, correction="hold", evidence="proof-one")
    assert decide(book, "current").action == "queue"


def test_audit_cannot_claim_no_impact_when_historical_exam_is_corrupt(tmp_path):
    path = tmp_path / "missing.db"
    book = open_book(path)
    _, exam_id = publish(book)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE exams SET cases=? WHERE id=?", ("[]", exam_id))
    with pytest.raises(ConflictError):
        book.evidence_impact("quality-check2")
    withdraw(book, "quality-check2")
    assert decide(book).action is None
