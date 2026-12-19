import pytest

from scripts.value import probe_study as study
from scripts.value.decisions import Row
from scripts.value.procedure_inputs import HOT, WIKI


def case(k: str, fold: int) -> Row:
    return {"id": k, "workflow": "f", "role": "linked", "signs": {"start": "lt"},
            "expert": "right", "options": {"left": "x", "right": "y"}, "fold": fold,
            "prompt": "prompt"}


def test_neither_unknown_nor_ambiguous_options_can_confirm_a_direction():
    left = {"exact": True}
    right = {"exact": False}
    assert study.winner({"left": left, "right": right}) == "left"
    assert study.winner({"left": left, "right": left}) == "neither"
    assert study.winner({"left": right, "right": right}) == "neither"
    with pytest.raises(ValueError):
        study.winner({"left": left})


def test_selection_keeps_teaching_and_new_roles_apart_and_never_uses_manual_choices():
    sample = {WIKI: [case(str(i), i) for i in range(5)], HOT: [case("h" + str(i), i)
                                                              for i in range(5)]}
    asked = []

    def reveal(key):
        asked.append(key)
        return "left"

    history, recipients, single = study.divide(sample, 0)
    assert {q["id"] for q in history} == {"2", "3", "4"}
    assert [q["id"] for q in single] == ["2"]
    assert [q["id"] for q in recipients] == ["0", "h0"]
    assert not any(q.keys() & {"expert", "winner", "options", "prompt"} for q in history)
    selection = study.order(history, single, 2)
    assert len(selection["weighted"]) == 1
    guesses = study.recommend(history, recipients, selection, reveal)
    assert set(asked) == {"2", "3", "4"}
    assert guesses["weighted.20"] == ["left", "left"]
    assert guesses["weighted.20"] == guesses["single"] == guesses["full"]
    assert guesses["sdk"] == [None, None]
    with pytest.raises(ValueError):
        study.recommend(history, recipients, {**selection, "weighted": ["0"]}, reveal)


def test_every_chosen_example_and_each_recommendation_are_bound():
    raw = {WIKI: [case(str(i), i) for i in range(5)], HOT: [case("x" + str(i), i)
                                                           for i in range(5)]}
    sealed = study.freeze(raw, lambda k: "left")
    assert len(sealed) == 5
    assert study.freeze(raw, lambda k: "right") != sealed
    swapped = {k: [{**q, "expert": None} for q in v] for k, v in raw.items()}
    assert study.freeze(swapped, lambda k: "left") == sealed
