import json
import sqlite3
from contextlib import closing

import pytest
from agent_growth import ConflictError, NotFoundError
from test_standards import (
    PERMISSIONS,
    active_report,
    approve,
    checks,
    decide,
    give_feedback,
    install,
    observations,
    open_book,
)

from server.models.standard import Proposal
from server.storage.events import digest


def role_tests(second="queue"):
    return [{**q, "role": role, "evidence": role + "-" + q["evidence"]}
            for role in PERMISSIONS for q in checks(second)]


def role_draft(book, tag="", target="queue"):
    return book.propose(
        event_id="candidate" + tag, roles=PERMISSIONS, require_role_exams=True,
        cognition_ids=observations(book, tag, target),
    )


def publish(book, tag="", target="queue", previous=None):
    draft = role_draft(book, tag, target)
    test = book.examine(draft, event_id="tests" + tag, cases=role_tests(target))
    receipt = approve(book, draft, test["exam_id"], tag)
    book.activate(draft, review_id=receipt, previous=previous)
    return draft, test["exam_id"]


def query(**updates):
    return {**dict(run_id="job", actor="chris", role="receive",
                   allowed_actions=["inspect", "queue", "hold"]), **updates}


def test_legacy_identifiers_and_approvals_do_not_claim_role_coverage(tmp_path):
    book = open_book(tmp_path / "shared.db")
    old, _ = install(book)
    legacy = old.model_dump(mode="json", exclude={"require_role_exams"})
    rebuilt = Proposal.model_validate(legacy)
    assert not rebuilt.require_role_exams
    assert rebuilt.revision == digest(["decision-standard-v1", legacy]) == old.revision
    assert rebuilt.candidate_name == old.candidate_name
    assert book.required_fact(**query()) is None
    assert decide(book).action == "queue" and not book.trace("job")["role_exams"]
    with pytest.raises(ValueError):
        book.examine(old, event_id="mix", cases=role_tests())
    stricter = Proposal.model_validate({**legacy, "require_role_exams": True})
    assert stricter.revision != old.revision and stricter.candidate_name != old.candidate_name
    with pytest.raises(ConflictError):
        book.examine(stricter, event_id="old-signature", cases=role_tests())


def test_every_role_needs_every_value_and_its_own_missing_case(tmp_path):
    book = open_book(tmp_path / "role.db")
    draft = role_draft(book)
    rows = role_tests()
    for i, invalid in enumerate([
        checks(), rows[:3], rows[:-1], rows[1:], rows[2:],
        [{**rows[0], "role": "other"}, *rows[1:]],
        [*rows, {**checks()[0], "evidence": "orphan"}],
        [{**rows[0], "evidence": rows[-1]["evidence"]}, *rows[1:]],
        [{**rows[0], "evidence": "verified-0"}, *rows[1:]],
    ]):
        with pytest.raises(ValueError):
            book.examine(draft, event_id="broken-" + str(i), cases=invalid)
    failed = book.examine(draft, event_id="one-wrong",
                          cases=[{**rows[0], "expected": "queue"}, *rows[1:]])
    assert not failed["passed"]
    with pytest.raises(ConflictError):
        approve(book, draft, failed["exam_id"])
    with pytest.raises(ValueError):
        book.propose(event_id="text", roles=PERMISSIONS, require_role_exams="true",
                     cognition_ids=observations(book))


def test_only_an_eligible_host_receives_the_required_field_and_version(tmp_path):
    db = tmp_path / "lookup.db"
    book = open_book(db)
    assert book.required_fact(**query()) is None
    active, _ = publish(book)
    reader = open_book(db)
    hint = reader.required_fact(**query())
    assert hint and hint.model_dump() == {"field": "stage", "revision": active.revision}
    assert not reader.receipts(active.revision).items
    for override in (dict(role="visitor"), dict(allowed_actions=[]), dict(risk_level="high"),
                     dict(allowed_actions=["hold"])):
        assert reader.required_fact(**query(**override)) is None
    with pytest.raises(ValueError):
        reader.required_fact(**query(facts={}))
    with pytest.raises(ValueError):
        reader.decide(**query(), facts={}, expected_revision="bad")
    assert reader.decide(**query(), facts={hint.field: "sent"},
                         expected_revision=hint.revision).action == "queue"
    assert reader.trace("job")["role_exams"]
    missing = query(run_id="empty")
    assert reader.decide(**missing, facts={}, expected_revision=hint.revision).reason == "unknown"
    assert reader.decide(**query(run_id="blocked", role="other"), facts={"stage": "sent"},
                         expected_revision=hint.revision).reason == "restricted"


def test_publication_change_and_withdrawal_fail_before_writing_any_new_receipt(tmp_path):
    db = tmp_path / "replace.db"
    book = open_book(db)
    original, _ = publish(book)
    old = book.required_fact(**query())
    next_one, _ = publish(open_book(db), "-two", "hold", original.revision)
    jobs = [dict(**query(run_id=str(i)), facts={"stage": "sent"}) for i in range(3)]
    with pytest.raises(ConflictError):
        book.decide_many(jobs, expected_revision=old.revision)
    assert not book.receipts(next_one.revision).items
    current = book.required_fact(**query())
    assert current and current.revision != old.revision
    book.engine.review(
        object_type="cognition", object_id=next_one.examples[0].cognition_id,
        reviewer="owner", decision="quarantine", event_id="withdraw",
    )
    assert book.required_fact(**query()) is None
    with pytest.raises(ConflictError):
        book.decide(**query(), facts={"stage": "sent"}, expected_revision=current.revision)
    with pytest.raises(NotFoundError):
        book.trace("job")


def test_role_reassignment_on_disk_does_not_count_as_valid_proof(tmp_path):
    path = tmp_path / "stored.db"
    book = open_book(path)
    draft, exam = publish(book)
    with closing(sqlite3.connect(path)) as db, db:
        rows = json.loads(db.execute("SELECT cases FROM exams WHERE id=?", (exam,)).fetchone()[0])
        assert {q["context"]["role"] for q in rows} == set(draft.roles)
        rows[0]["context"]["role"] = rows[-1]["context"]["role"]
        db.execute("UPDATE exams SET cases=? WHERE id=?", (json.dumps(rows), exam))
    assert book.required_fact(**query()) is None
    assert decide(book).reason == "unavailable"


def test_feedback_keeps_the_role_exam_requirement(tmp_path):
    book = open_book(tmp_path / "updated.db")
    old, _ = publish(book)
    give_feedback(book, "origin", "tim", "receive", suggestion="hold")
    draft = book.propose_changes(event_id="todo", report=active_report(book))
    assert draft.require_role_exams
    with pytest.raises(ValueError):
        book.examine(draft, event_id="shortcut", cases=checks("hold"))
    exam = book.examine(draft, event_id="new", cases=role_tests("hold"))
    receipt = approve(book, draft, exam["exam_id"], "-replacement")
    book.activate(draft, review_id=receipt, previous=old.revision)
    assert decide(book).action == "hold"


def test_a_manually_rebuilt_correction_cannot_skip_the_per_role_check(tmp_path):
    book = open_book(tmp_path / "manual.db")
    old, _ = publish(book)
    _, source = give_feedback(book, "job", "tim", "quality", suggestion="hold")
    draft = book.propose(
        event_id="manual", roles=PERMISSIONS, cognition_ids=[old.examples[0].cognition_id, source],
    )
    exam = book.examine(draft, event_id="new", cases=checks("hold"))
    receipt = approve(book, draft, exam["exam_id"], "-replacement")
    with pytest.raises(ConflictError):
        book.activate(draft, review_id=receipt, previous=old.revision)


def test_overlarge_role_by_state_product_cannot_be_examined(tmp_path):
    book = open_book(tmp_path / "size.db")
    sources = observations(book)
    sources.append(book.contribute(
        event_id="third", contributor="c", field="stage", value="shipped",
        correction="queue", observed="queue", evidence="third-ref",
    ))
    with pytest.raises(ValueError, match="100-case"):
        book.propose(event_id="draft", roles=[f"r{i}" for i in range(26)],
                     cognition_ids=sources, require_role_exams=True)
    assert book.propose(event_id="draft", roles=[f"r{i}" for i in range(25)],
                        cognition_ids=sources, require_role_exams=True).require_role_exams
