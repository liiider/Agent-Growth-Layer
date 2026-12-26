import pytest

from scripts.value import execution_methods, visibility


def _question():
    history = [
        ({"start": "lt", "span": "lt"}, "left"),
        ({"start": "gt", "span": "lt"}, "right"),
        ({"start": "lt", "span": "gt"}, "left"),
    ]
    return execution_methods.Question("job", {"start": "gt", "span": "gt"}, history,
                                      "start", "min")


def test_infer_required_fields_from_manual_comparator_without_recipient_inputs():
    assert visibility.expected(("died", "earlier")) == ("end", "lt")
    assert visibility.expected(("born", "later")) == ("start", "gt")
    assert visibility.expected(("lived", "longer")) == ("span", "gt")
    assert visibility.expected(("none",)) is None


def test_all_subsets_include_empty_and_full_and_ignore_hidden_values():
    p = _question()
    assert len(set(visibility.MASKS)) == 8
    first = visibility.advice(p, ("span",))
    changed = execution_methods.Question("job", {"start": "lt", "span": "gt"},
                                        p.history, p.field, p.direction)
    assert first == visibility.advice(changed, ("span",))
    assert first["sdk"] == first["field"] == first["guarded"] == (None, 0)
    assert all(s == (None, 0) for s in visibility.advice(p, ()).values())
    result = visibility.advice(p, ("start",))
    assert result["sdk"] == result["guarded"] == result["projected"] == ("right", 1)
    assert result["exact"] == (None, 1)
    with pytest.raises(ValueError):
        visibility.advice(p, ("bogus",))


def test_action_without_the_requested_field_is_unsupported_even_if_it_matches_an_answer():
    assert visibility.outcome(False, "right", "right") == "unsupported"
    assert visibility.outcome(False, "left", None) == "withheld"
    assert visibility.outcome(True, "left", "left") == "correct"
    assert visibility.outcome(True, "right", "left") == "wrong"
    assert visibility.outcome(True, "left", None) == "missed"
