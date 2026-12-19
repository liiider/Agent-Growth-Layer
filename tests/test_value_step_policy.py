import pytest

from scripts.value import step_policy as policy


def sample(i, nav, goal, pattern, role="linked", n=2):
    return {"id": str(i), "worker": "w1", "nav": nav, "goal": [goal],
            "role": role, "n": n, "teaching": pattern}


def test_missing_combinations_can_transfer_separately_without_names_or_answers():
    rows = [sample(1, "leader", "end", "boss.min_end"),
            sample(2, "none", "start", "self.max_start", "direct")]
    example = {"id": "3", "nav": "leader", "goal": ["start"], "role": "linked", "n": 2,
               "expert": "boss.min_end", "options": {"boss.max_start": "digest"}}
    arms = policy.propose(rows, [example])
    assert arms["parts"] == ["boss.max_start"]
    assert arms["whole"] == [None] and arms["own"] == [None]
    assert arms["expert"] == ["boss.min_end"]
    assert policy.unseen(rows, example, "boss.max_start")
    assert arms["w1"] == arms["parts"]
    assert arms["w2"] == [None]


def test_disagreement_missing_steps_and_incompatible_arity_cannot_be_filled_from_expert():
    rows = [sample(1, "leader", "year", "boss.min_end"),
            sample(2, "leader", "year", "boss.max_end")]
    example = {"id": "3", "nav": "leader", "goal": ["year"], "role": "linked", "n": 2,
               "expert": "boss.max_end", "options": {"boss.min_end": "digest"}}
    arms = policy.propose(rows, [example, {"id": "4"}])
    for key in ("parts", "whole", "nearest"):
        assert arms[key] == [None, None]
    assert policy.propose(rows[:1], [{**example, "n": 1}])["parts"] == [None]
    with pytest.raises(ValueError):
        policy.propose(rows, [{**example, "teaching": "boss.min_end"}])
    with pytest.raises(ValueError):
        policy.propose(rows, [{**example, "id": "1"}])
    with pytest.raises(ValueError):
        policy.propose(rows + [rows[0]], [example])


def test_unknown_navigation_and_unavailable_history_do_not_use_caller_suggestion():
    rows = [sample(1, "self", "year", "self.min_end", "direct"), {"id": "2", "worker": "w2"}]
    queries = [{"id": "3", "nav": "creator", "goal": ["year"], "role": "linked", "n": 2,
                "expert": "author.min_end", "options": {}}]
    arms = policy.propose(rows, queries)
    assert arms["parts"] == [None] and arms["whole"] == [None]
    assert arms["nearest"] == ["self.min_end"]
