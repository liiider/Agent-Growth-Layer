import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from typing import Any

import pytest
from agent_growth import ConflictError, GrowthEngine, NotFoundError, StandardBook
from pydantic import ValidationError

SCOPE = dict(agent_id="desk", domain="support", intent="dispatch")
PERMISSIONS = ["receive", "quality"]


def open_book(path, **overrides):
    engine = GrowthEngine(path)
    return engine.standards(**{**SCOPE, **overrides})


def observations(book, suffix="", second="queue"):
    return [
        book.contribute(
            event_id=f"record-{index}{suffix}", contributor=actor,
            field="stage", value=value, correction=action, observed="record",
            evidence=f"verified-{index}{suffix}",
        )
        for index, (actor, value, action) in enumerate([
            ("amy", "arrived", "inspect"), ("ben", "sent", second)
        ])
    ]


def draft_of(book, suffix="", second="queue"):
    sources = observations(book, suffix, second)
    return book.propose(
        event_id="proposal" + suffix, cognition_ids=sources, roles=PERMISSIONS,
    )


def checks(second="queue"):
    return [
        {"value": "arrived", "expected": "inspect", "evidence": "check1"},
        {"value": "sent", "expected": second, "evidence": "check2"},
        {"value": None, "expected": None, "evidence": "check3"},
    ]


def examine(book, draft, suffix="", second="queue"):
    result = book.examine(draft, event_id="exam" + suffix, cases=checks(second))
    assert result["passed"] and result["new_status"] == "needs_review"
    return result["exam_id"]


def approve(book, draft, exam_id, suffix=""):
    return book.approve(draft, event_id="review" + suffix, reviewer="owner", exam_id=exam_id)


def install(book, suffix="", second="queue", previous=None):
    draft = draft_of(book, suffix, second)
    exam = examine(book, draft, suffix, second)
    review = approve(book, draft, exam, suffix)
    assert book.activate(draft, review_id=review, previous=previous) == draft.revision
    return draft, review


def decide(book, run_id="job", **overrides):
    args = dict(run_id=run_id, actor="chris", role="receive", facts={"stage": "sent"},
                allowed_actions=["inspect", "queue", "hold"])
    return book.decide(**{**args, **overrides})


def test_after_handover_only_approved_and_activated_mapping_is_visible(tmp_path):
    path = tmp_path / "trial.db"
    book = open_book(path)
    assert isinstance(book, StandardBook)
    draft = draft_of(book)
    assert draft_of(book) == draft
    assert decide(book, "before").action is None
    pending = examine(book, draft)
    assert decide(book, "pending").action is None
    with pytest.raises(ConflictError):
        book.approve(draft, reviewer="amy", exam_id=pending, event_id="self")
    review = approve(book, draft, pending)
    assert approve(book, draft, pending) == review
    assert decide(book, "not_active").action is None
    with pytest.raises((ConflictError, NotFoundError)):
        book.activate(draft, review_id="other-review")
    assert book.activate(draft, review_id=review) == draft.revision
    assert book.activate(draft, review_id=review) == draft.revision
    other = open_book(path)
    result = decide(other)
    assert result.action == "queue" and result.revision == draft.revision
    assert result == decide(other)
    assert decide(other, "quality", actor="dave", role="quality").action == "queue"
    assert decide(other, "next", facts={"stage": "arrived"}).action == "inspect"
    with pytest.raises(ConflictError):
        decide(other, actor="someone_else")
    record = other.trace("job")
    assert record["review_id"] == review and record["exam_id"] == pending
    assert record["skill_id"] == draft.skill_id
    assert len(record["sources"]) == 2
    assert "facts" not in record and "amy" not in str(record)
    assert "sent" not in str(record)


def test_missing_conflicting_unallowed_or_cross_scope_never_gives_an_action(tmp_path):
    project = tmp_path / "project.db"
    book = open_book(project)
    draft, review = install(book)
    for i, change in enumerate([
        {"facts": {}}, {"facts": {"stage": "unsure"}}, {"facts": {"other": "sent"}},
        {"facts": {"stage": None}}, {"allowed_actions": []}, {"role": "visitor"},
        {"allowed_actions": ["inspect"]}, {"risk_level": "high"},
    ]):
        result = decide(book, f"test-{i}", **change)
        assert result.action is None and result.reason != "matched"
    decide(book)
    for other in [open_book(tmp_path / "different.db"), open_book(project, intent="other"),
                  open_book(project, domain="different"), open_book(project, agent_id="outsider")]:
        with pytest.raises(NotFoundError):
            other.trace("job")
        assert decide(other).action is None
        with pytest.raises((ConflictError, NotFoundError)):
            other.activate(draft, review_id=review)
    invalid: list[dict[str, Any]] = [
        {"facts": {"stage": True}}, {"role": "receive "},
        {"allowed_actions": ["queue", "queue"]}, {"run_id": "../secret"},
    ]
    for change in invalid:
        with pytest.raises(ValueError):
            decide(book, **change)


def test_reject_incomplete_ambiguous_or_recycled_evidence(tmp_path):
    book = open_book(tmp_path / "a.db")
    refs = observations(book)
    conflict = book.contribute(event_id="bad", contributor="ben", field="stage", value="sent",
                               observed="queue", correction="hold", evidence="new")
    for index, keys in enumerate([refs[:1], refs * 2, [*refs, conflict]]):
        with pytest.raises(ValueError):
            book.propose(event_id=f"draft-{index}", cognition_ids=keys, roles=PERMISSIONS)
    draft = draft_of(book)
    for cases in [checks()[:-1], checks()[1:],
                  [{**row, "evidence": "check1"} for row in checks()],
                  [*checks()[:2], {**checks()[-1], "evidence": "verified-0"}]]:
        with pytest.raises(ValueError):
            book.examine(draft, event_id="bad-exam", cases=cases)
    failed = book.examine(draft, event_id="wrong-check", cases=checks("hold"))
    assert failed["passed"] is False
    with pytest.raises(ConflictError):
        approve(book, draft, failed["exam_id"])
    exam = examine(book, draft)
    with pytest.raises(ConflictError):
        approve(book, draft, "wrong-exam")
    review = approve(book, draft, exam)
    with pytest.raises(ConflictError):
        book.activate(draft.model_copy(update={"roles": ("visitor",)}), review_id=review)
    with pytest.raises(ValidationError):
        draft.roles = ("visitor",)


def test_replacement_revocation_and_replay_are_fail_closed(tmp_path):
    path = tmp_path / "history.db"
    book = open_book(path)
    old, review = install(book)
    assert decide(book).action == "queue"
    candidate = draft_of(book, "-two", "hold")
    pending = examine(book, candidate, "-two", "hold")
    updated = approve(book, candidate, pending, "-two")
    with pytest.raises(ConflictError):
        book.activate(candidate, review_id=updated)
    assert decide(book, "old").action == "queue"
    book.activate(candidate, review_id=updated, previous=old.revision)
    assert decide(book, "new").action == "hold"
    with pytest.raises(ConflictError):
        decide(book)
    with pytest.raises(ConflictError):
        book.activate(old, review_id=review, previous=candidate.revision)
    GrowthEngine(path).review(object_type="skill", object_id=candidate.skill_id,
                              skill_version=candidate.version, decision="quarantine",
                              reviewer="owner", event_id="withdraw")
    assert decide(book, "after").action is None
    with pytest.raises(ConflictError):
        decide(book, "new")
    assert book.trace("job")["revision"] == old.revision
    assert book.trace("new")["action"] == "hold"


@pytest.mark.parametrize("strategy", ["recency", "bm25"])
def test_structured_contributions_never_leak_to_prompt_guidance(tmp_path, strategy):
    engine = GrowthEngine(tmp_path / "trusted.db", retrieval_strategy=strategy)
    book = engine.standards(**SCOPE)
    refs = observations(book)

    def offered():
        return engine.guide(**SCOPE, risk_level="medium", context={"message": "stage sent queue"})

    assert set(refs).isdisjoint(rule["id"] for rule in offered().rules)
    draft, _ = install(book)
    assert draft.skill_id not in {rule["id"] for rule in offered().rules}
    assert "queue" not in offered().to_prompt()


def test_revoke_source_and_retry_concurrently(tmp_path):
    path = tmp_path / "test.db"
    book = open_book(path)
    draft, _ = install(book)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: decide(book), range(6)))
    assert all(r == results[0] and r.action == "queue" for r in results)
    GrowthEngine(path).review(object_type="cognition", object_id=draft.examples[0].cognition_id,
                              decision="quarantine", reviewer="owner", event_id="revoke-source")
    assert decide(book, "later").action is None
    with pytest.raises(ConflictError):
        decide(book)


def test_changed_draft_and_passing_generic_exam_cannot_authorize_actions(tmp_path):
    book = open_book(tmp_path / "generic.db")
    draft = draft_of(book)
    with pytest.raises(ConflictError):
        book.examine(draft.model_copy(update={"roles": ("visitor",)}),
                     event_id="hidden", cases=checks())
    result = book.engine.run_exam(
        draft.skill_id, event_id="passing", skill_version=draft.version, evaluator="checks",
        case_version=draft.revision, require_human_review=True,
        cases=[{"input": "a", "actual_output": "ok", "expected_behavior": ["ok"]}],
    )
    assert result["passed"]
    with pytest.raises(ConflictError):
        approve(book, draft, result["exam_id"])
    generic = book.engine.review(
        object_type="skill", object_id=draft.skill_id, skill_version=draft.version,
        decision="approve", reviewer="owner", event_id="generic-review",
        exam_id=result["exam_id"], metadata={"standard": draft.revision},
    )
    with pytest.raises(ConflictError):
        book.activate(draft, review_id=generic["review_id"])
    assert decide(book).action is None


def test_no_placeholder_values_or_invalid_reviewer_identity(tmp_path):
    book = open_book(tmp_path / "placeholder.db")
    for value in ["unknown", "conflict", "defer"]:
        with pytest.raises(ValueError):
            book.contribute(event_id="record", contributor="amy", field="stage", value=value,
                            observed="inspect", correction="queue", evidence="not-real")
    draft = draft_of(book)
    exam = examine(book, draft)
    other = book.engine.review(
        object_type="skill", object_id=draft.skill_id, skill_version=draft.version,
        decision="approve", reviewer="amy ", event_id="not-independent",
        exam_id=exam, metadata={"standard": draft.revision},
    )
    with pytest.raises(ConflictError):
        book.activate(draft, review_id=other["review_id"])
    assert decide(book).action is None


def test_parallel_publications_require_a_single_winner(tmp_path):
    book = open_book(tmp_path / "race.db")
    old, _ = install(book)
    jobs = []
    for suffix, action in [("-one", "hold"), ("-two", "record")]:
        draft = draft_of(book, suffix, action)
        exam = examine(book, draft, suffix, action)
        jobs.append((draft, approve(book, draft, exam, suffix)))

    def attempt(job):
        try:
            return book.activate(job[0], review_id=job[1], previous=old.revision)
        except ConflictError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        published = list(filter(None, pool.map(attempt, jobs)))
    assert len(published) == 1
    result = decide(book, allowed_actions=["hold", "record"])
    assert result.revision == published[0]
    assert result.action == next(
        item.action("sent") for item, _ in jobs if item.revision == published[0]
    )


def test_inconsistent_evidence_is_not_served_as_a_current_decision(tmp_path):
    path = tmp_path / "changed.db"
    book = open_book(path)
    draft, _ = install(book)
    assert decide(book).action == "queue"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE exams SET cases=? WHERE skill_id=?", ("[]", draft.skill_id))
    assert decide(book, "invalidated").action is None
    with pytest.raises(ConflictError):
        decide(book)
    assert book.trace("job")["action"] == "queue"


def test_new_worker_can_propose_a_correction_only_from_their_live_decision(tmp_path):
    path = tmp_path / "relearn.db"
    book = open_book(path)
    old, _ = install(book)
    request = dict(run_id="job", actor="chris", role="quality", facts={"stage": "sent"},
                   allowed_actions=["inspect", "queue", "hold"])

    def correct(**edits):
        return book.correct(event_id="fix", request={**request, **edits},
                            correction="hold", evidence="new-proof")

    with pytest.raises(NotFoundError):
        correct()
    assert book.decide(**request).action == "queue"
    with pytest.raises(ConflictError):
        correct(actor="other")
    with pytest.raises(ConflictError):
        correct(facts={"stage": "arrived"})
    for bad in ["queue", "outside"]:
        with pytest.raises(ConflictError):
            book.correct(event_id="fix", request=request, correction=bad, evidence="new-proof")
    fix = correct()
    assert fix == correct()
    assert book.decide(**{**request, "run_id": "pending"}).action == "queue"
    refs = [old.examples[0].cognition_id, fix]
    candidate = book.propose(event_id="relearn", cognition_ids=refs, roles=PERMISSIONS)
    exam = examine(book, candidate, "-feedback", "hold")
    with pytest.raises(ConflictError):
        book.approve(candidate, event_id="self", reviewer="chris", exam_id=exam)
    review = approve(book, candidate, exam, "-feedback")
    book.activate(candidate, review_id=review, previous=old.revision)
    other = open_book(path)
    assert decide(other, "reassigned", actor="dave").action == "hold"
    assert other.trace("reassigned")["corrected_runs"] == ["job"]
    assert other.trace("job")["action"] == "queue"
    with pytest.raises(ConflictError):
        correct()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE standard_decisions SET request_digest=? WHERE run_id=?", ("x", "job"))
    assert decide(other, "after-corruption").action is None


def test_rejected_or_stale_receipt_cannot_authorize_a_publication(tmp_path):
    book = open_book(tmp_path / "clash.db")
    old, _ = install(book)
    request = dict(run_id="job", actor="chris", role="quality", facts={"stage": "sent"},
                   allowed_actions=["inspect", "queue", "hold"])
    denied = {**request, "role": "outsider", "run_id": "denied"}
    assert book.decide(**denied).action is None
    with pytest.raises(ConflictError):
        book.correct(event_id="attempt", request=denied, correction="hold", evidence="receipt")
    book.decide(**request)
    ref = book.correct(event_id="fix", request=request, correction="hold", evidence="new-proof")
    candidate = book.propose(event_id="edit", roles=PERMISSIONS,
                             cognition_ids=[old.examples[0].cognition_id, ref])
    exam = examine(book, candidate, "-pending", "hold")
    review = approve(book, candidate, exam, "-pending")
    current, _ = install(book, "-first", "record", old.revision)
    with pytest.raises(ConflictError):
        book.activate(candidate, review_id=review, previous=current.revision)
    assert decide(book, "current", allowed_actions=["record"]).action == "record"


def test_batch_decisions_preserve_per_item_authority_order_and_freshness(tmp_path):
    book = open_book(tmp_path / "batch.db")
    old, _ = install(book)
    request = dict(actor="chris", role="quality", facts={"stage": "sent"},
                   allowed_actions=["inspect", "queue", "hold"])
    changes: list[dict[str, Any]] = [
        {}, {"role": "visitor"}, {"facts": {}}, {"facts": {"stage": "arrived"}},
        {"risk_level": "high"}, {"allowed_actions": []}, {"facts": {"stage": "outside"}},
    ]
    items = [{**request, "run_id": f"job{i}", **rule} for i, rule in enumerate(changes)]
    result = book.decide_many(items)
    assert [r.action for r in result] == ["queue", None, None, "inspect", None, None, None]
    assert [r.reason for r in result] == [
        "matched", "restricted", "unknown", "matched", "restricted", "restricted", "unknown",
    ]
    assert book.decide_many(items[::-1]) == result[::-1]
    assert all(r == book.decide(**item) for r, item in zip(result, items, strict=True))
    for response in result:
        assert book.trace(response.run_id)["revision"] == response.revision
    install(book, "-new", "hold", old.revision)
    with pytest.raises(ConflictError):
        book.decide_many([{**request, "run_id": "fresh"}, *items])
    with pytest.raises(NotFoundError):
        book.trace("fresh")
    assert book.decide_many([{**request, "run_id": "fresh"}])[0].action == "hold"


def test_batch_validation_and_conflict_leave_no_partial_receipts(tmp_path):
    book = open_book(tmp_path / "atomic.db")
    install(book)
    request = dict(run_id="request", actor="chris", role="quality", facts={"stage": "sent"},
                   allowed_actions=["inspect", "queue"])
    group = [{**request, "run_id": f"batch-{i}"} for i in range(65)]
    for jobs in [[], [request] * 2, group, [request, {**request, "role": " quality"}]]:
        with pytest.raises(ValueError):
            book.decide_many(jobs)
    with pytest.raises(NotFoundError):
        book.trace("request")
    assert len(book.decide_many(group[:64])) == 64
    with pytest.raises(ConflictError):
        book.decide_many([request, {**group[25], "actor": "other"}])
    with pytest.raises(NotFoundError):
        book.trace("request")


def give_feedback(book, run, actor, role, suggestion="hold"):
    request = dict(run_id=run, actor=actor, role=role, facts={"stage": "sent"},
                   allowed_actions=["queue", "inspect", "hold", "check"])
    assert book.decide(**request).action == "queue"
    ref = book.correct(event_id="report-" + run, request=request,
                       correction=suggestion, evidence="proof-" + run)
    return request, ref


def active_report(book: StandardBook):
    report = book.pending_changes()
    assert report is not None
    return report


def test_feedback_collection_retains_all_workers_and_blocks_a_late_minority(tmp_path):
    path = tmp_path / "community.db"
    book = open_book(path)
    assert book.pending_changes() is None
    old, _ = install(book)
    assert not active_report(book).changes
    request, a = give_feedback(book, "alpha", "chris", "receive")
    book.correct(event_id="second-submission", request=request,
                 correction="hold", evidence="same-incident")
    incomplete = active_report(book)
    _, b = give_feedback(book, "beta", "dave", "quality")
    owner = open_book(path)
    report = active_report(owner)
    assert report.revision == old.revision and not report.conflicted
    assert open_book(path, domain="other").pending_changes() is None
    item, = report.changes
    assert item.value == "sent" and item.proposed == "hold" and item.current == "queue"
    assert item.submissions == 3 and item.workers == 2 and item.roles == ("quality", "receive")
    assert set(item.sources) == {a, b}
    assert "chris" not in str(report) and "dave" not in str(report)
    with pytest.raises(ConflictError):
        owner.propose_changes(event_id="incomplete", report=incomplete)
    draft = owner.propose_changes(event_id="work", report=report)
    assert draft.roles == old.roles and draft.action("arrived") == old.action("arrived")
    assert set(x.cognition_id for x in draft.examples) == {a, b, old.examples[0].cognition_id}
    exam = examine(owner, draft, "-draft", "hold")
    with pytest.raises(ConflictError):
        owner.approve(draft, event_id="self-sign", reviewer="dave", exam_id=exam)
    review = approve(owner, draft, exam, "-draft")
    _, issue = give_feedback(book, "gamma", "emil", "quality", suggestion="check")
    revised = active_report(owner)
    assert revised.conflicted and len(revised.changes) == 2
    with pytest.raises(ConflictError):
        owner.propose_changes(event_id="contested", report=revised)
    with pytest.raises(ConflictError):
        owner.activate(draft, review_id=review, previous=old.revision)
    assert decide(book, "still").action == "queue"
    owner.engine.review(
        object_type="cognition", object_id=issue, decision="quarantine", reviewer="owner",
        event_id="dispute", notes="Isolated simulation: the conflicting source was invalid.",
    )
    assert owner.pending_changes() == report
    owner.activate(draft, review_id=review, previous=old.revision)
    assert not active_report(owner).changes
    assert decide(book, "revised").action == "hold"
    assert set(owner.trace("revised")["corrected_runs"]) == {"alpha", "beta"}
    with pytest.raises(ConflictError):
        owner.propose_changes(event_id="outdated", report=report)


def test_no_stale_or_unendorsed_update_after_source_rejection(tmp_path):
    book = open_book(tmp_path / "rejected.db")
    old, _ = install(book)
    with pytest.raises(ConflictError):
        book.propose_changes(event_id="blank", report=active_report(book))
    _, ref = give_feedback(book, "source", "frank", "receive")
    report = active_report(book)
    book.engine.review(object_type="cognition", object_id=ref, decision="reject",
                       reviewer="owner", event_id="reject-feedback")
    assert not active_report(book).changes
    with pytest.raises(ConflictError):
        book.propose_changes(event_id="invalid", report=report)
    book.engine.review(object_type="skill", object_id=old.skill_id, decision="quarantine",
                       reviewer="owner", event_id="withdraw")
    assert book.pending_changes() is None


def test_owner_finds_affected_runs_without_retaining_facts_or_claiming_execution(tmp_path):
    path = tmp_path / "lookback.db"
    book = open_book(path)
    draft, _ = install(book)
    assert not book.receipts(draft.revision).items
    for run in ("ticket-z", "ticket-a", "ticket-b", "ticket-a"):
        decide(book, run, role="quality")
    decide(book, "unknown", facts={})
    decide(book, "blocked", role="other")
    decide(book, "high", risk_level="high")
    book.engine.review(
        object_type="skill", object_id=draft.skill_id, decision="quarantine", reviewer="owner",
        event_id="stop",
    )
    assert not decide(book, "after").action
    owner = open_book(path)
    first = owner.receipts(draft.revision, limit=2)
    assert [r.run_id for r in first.items] == ["ticket-z", "ticket-a"]
    assert first.next_after == "ticket-a" and first.items[1].role == "quality"
    second = owner.receipts(draft.revision, limit=2, after=first.next_after)
    assert second.next_after is None
    assert [(x.run_id, x.reason) for x in second.items] == [
        ("ticket-b", "matched"), ("unknown", "unknown"),
    ]
    assert all(key not in first.model_dump_json() for key in ("chris", "stage", "executed"))
    with pytest.raises(NotFoundError):
        open_book(path, domain="other").receipts(draft.revision)
    with pytest.raises(NotFoundError):
        owner.receipts(draft.revision, after="blocked")
    for limit in (True, 0, 65):
        with pytest.raises(ValueError):
            owner.receipts(draft.revision, limit=limit)


def test_lookup_blocks_foreign_cursors_and_invalid_recorded_actions(tmp_path):
    path = tmp_path / "lookback.db"
    book = open_book(path)
    previous, _ = install(book)
    decide(book, "original")
    newer, _ = install(book, "-second", "hold", previous.revision)
    decide(book, "replacement")
    with pytest.raises(NotFoundError):
        book.receipts(previous.revision, after="replacement")
    assert book.receipts(newer.revision).items[0].action == "hold"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE standard_decisions SET result=replace(result,?,?) WHERE run_id=?",
                   ("hold", "other", "replacement"))
    with pytest.raises(ConflictError):
        book.receipts(newer.revision)
    with pytest.raises(ConflictError):
        book.trace("replacement")
