import pytest

from scripts.value import onboard_run as run


def test_acceptance_requires_both_roles_and_charges_even_for_failed_exams():
    a = {"correct": 40, "wrong": 0, "roles": {"direct": [32, 0], "linked": [8, 0]}}
    assert run.enough(a, a, 70, 100)
    assert not run.enough(a, a, 71, 100)
    assert not run.enough({**a, "correct": 39}, a, 60, 100)
    assert not run.enough({**a, "wrong": 1}, a, 60, 100)
    assert not run.enough({**a, "roles": {"direct": [36, 0], "linked": [4, 0]}}, a, 30, 100)


def test_receipt_retains_a_known_workflow_with_no_allowed_action():
    tasks = [{"id": "a"}, {"id": "b", "workflow": "f", "role": "direct", "signs": {}},
             {"id": "c", "workflow": "f", "role": "linked", "signs": {"start": "lt"}},
             {"id": "d", "workflow": "f", "role": "direct", "signs": {"start": "gt"}}]
    rules = {"f": {"field": "start", "roles": ["direct"], "table": {"lt": "left", "gt": "right"}}}
    proof = {"f": {"revision": "revision"}}
    records, counts = run.expect(tasks, rules, proof)
    assert records == {"a": [None, None, None], "b": [None, "unknown", "revision"],
                       "c": [None, "restricted", None], "d": ["right", "matched", "revision"]}
    assert counts == {"f": {"unknown": ["b"], "suggested": ["d"]}}
    with pytest.raises(ValueError):
        run.expect(tasks, rules, {})
