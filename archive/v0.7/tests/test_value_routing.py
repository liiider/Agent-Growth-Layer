from itertools import permutations

import pytest

from scripts.value.routing import advise, clauses, cosine, unit


def test_split_does_not_need_a_question_or_special_case_dictionary():
    assert clauses("首次先核对。再次则查历史。") == ("首次先核对", "再次则查历史")
    assert clauses("未提交时先草拟，提交后先撤回。") == ("未提交时先草拟", "提交后先撤回")
    assert clauses("只读。") == ("只读",)
    assert cosine(unit([3, 4]), unit([0, 4])) == pytest.approx(0.8)
    for invalid in [[], [0, 0], [float("nan")], [True], [float("inf")]]:
        with pytest.raises(ValueError):
            unit(invalid)


def test_routing_can_abstain_and_ignore_display_position():
    embedding = {
        "task": (1.0, 0.0), "new": (1.0, 0.0), "old": (0.0, 1.0),
        "new。old。": unit([1, 1]), "ambiguous": unit([1, 1]),
        "alpha": (1.0, 0.0), "beta": (0.0, 1.0), "neither": (-1.0, 0.0),
    }
    for actions in permutations(["alpha", "beta", "neither"]):
        chosen = advise("task", actions, "new。old。", embedding)
        assert chosen["pair"] == chosen["confident"] == "alpha"
        assert advise("ambiguous", actions, "new。old。", embedding)["confident"] is None
        assert advise("task", actions, None, embedding)["confident"] is None
    with pytest.raises(ValueError):
        advise("task", ("alpha", "beta", "alpha"), "old", embedding)


def test_global_assignment_can_resolve_two_clauses_preferring_same_action():
    embedding = {
        "q": unit([1, 1]), "r": unit([1, 1]), "s": unit([1, 0]),
        "r。s": unit([1, 0]), "a": unit([1, 0]), "b": unit([0, 1]), "c": unit([-1, 0]),
    }
    decision = advise("q", ("a", "b", "c"), "r。s", embedding)
    assert decision["nearest"] == "a" and decision["pair"] == "b"
