import pytest

from scripts.value import allocation_study as a


def test_equal_limit_does_not_allow_extra_deadweight_or_training_on_exams():
    old = {"correct": 93, "wrong": 0}
    assert a.prefer({**old, "correct": 94}, old, 300, 310)
    assert not a.prefer({**old, "correct": 102}, old, 300, 310, margin=10)
    assert not a.prefer(old, old, 311, 310)
    assert not a.prefer({**old, "wrong": 1}, old, 300, 310)


def test_live_claims_need_to_be_unambiguous_and_scoped_to_their_role():
    workflow = {"roles": ["direct"], "field": "start", "table": {"lt": "left", "gt": "right"}}
    batch = [{"id": "a", "workflow": "k", "role": "linked", "signs": {"start": "lt"}},
             {"id": "b", "workflow": "k", "role": "direct", "signs": {"start": "lt"}},
             {"id": "c"}]
    assert a.serve({"k": workflow}, batch, "joint") == {"a": None, "b": "left", "c": None}
    personal = {"linked": {}, "direct": {"k": workflow}}
    assert a.serve(personal, batch, "own") == {"a": None, "b": "left", "c": None}
    with pytest.raises(ValueError):
        a.serve(personal, batch + [batch[0]], "own")
