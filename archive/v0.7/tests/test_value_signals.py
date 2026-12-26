import pytest

from scripts.value import procedures as ops
from scripts.value import signals as sig
from scripts.value.decisions import Row


def pair(k, start, end) -> Row:
    return {"id": k, "workflow": "dates", "role": "direct", "signs": {"start": start, "end": end}}


def test_retraction_conflicting_choice_and_unsolicited_records_are_different_signals():
    lessons = [{**pair(k, s, s), "winner": "left" if s == "lt" else "right"}
               for k, s in zip("abc", ("lt", "lt", "gt"), strict=True)]
    plans = ops._fit(lessons)
    case = pair("e", "lt", "gt")
    assert ops._choose(plans, case) is None
    assert sig.flags(plans, case, "left", False) == {
        "source": False, "decision": False, "operation": True, "every": True,
        "raw_decision": False, "raw_operation": True,
    }
    for mode in ("source", "decision", "operation", "every"):
        assert sig.flags({}, case, "right", True)[mode]
    with pytest.raises(ValueError):
        sig.flags(plans, case, "", True)


def test_an_unseen_exception_cannot_be_detected_by_a_prediction():
    assert not sig.visible("abc", 0) and sig.visible("abc", 100)
    assert sorted(sig.visible("abc", n) for n in sig.RATES) == [
        sig.visible("abc", n) for n in sig.RATES
    ]
    with pytest.raises(ValueError):
        sig.visible("abc", 101)


def test_unrecognizable_generated_answers_cannot_be_treated_as_a_preference():
    q = {"options": {"left": "a", "right": "b"}}
    assert sig.option(q, "a") == "left"
    assert sig.option(q, "b") == "right"
    assert sig.option(q, "c") is None
    assert sig.option({"options": {"left": "a", "right": "a"}}, "a") is None
