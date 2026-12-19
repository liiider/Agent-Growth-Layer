import pytest

from scripts.value import outcome_study as run
from scripts.value.decisions import hash_value


def lesson(i, winner="a"):
    action = "self.min_start"
    return {
        "id": hash_value(i), "worker": "w1", "nav": hash_value("self"), "role": "direct",
        "n": 2, "goal": [hash_value("birth")],
        "options": {action: hash_value("a"), "self.max_start": hash_value("b")},
        "verified": hash_value(winner), "expert": action,
    }


def test_unchosen_feedback_does_not_change_first_choices_or_predictions():
    rows = [lesson(i) for i in range(12)]
    order = run.sequence(rows, "active", 0)
    first = [rows[i] for i in order[:2]]
    query = {k: v for k, v in lesson(100).items() if k not in {"verified", "worker"}}
    original = [{"id": r["id"], "worker": "w1", "teaching": r["expert"], "role": r["role"],
                 "goal": r["goal"], "nav": r["nav"], "n": r["n"]} for r in rows]
    actions = run.choices(first, original, [query], controls=True)
    assert actions["parts"] == ["self.min_start"]
    unseen = order[2]
    rows[unseen] = lesson(unseen, "b")
    revised = run.sequence(rows, "active", 0)
    assert revised[:3] == order[:3]
    assert run.choices([rows[i] for i in revised[:2]], original, [query], controls=True) == actions
    declined = run.choices([rows[i] for i in revised[:3]], original, [query], controls=True)
    assert declined["parts"] == declined["reviewed_manual"] == [None]
    assert declined["nearest"] == ["self.min_start"]
    with pytest.raises(ValueError):
        run.choices(first, original, [lesson(100)], controls=True)


def test_limit_is_in_reviews_and_unparsed_or_empty_evidence_cannot_be_counted():
    rows = [lesson(i) for i in range(7)] + [{"id": hash_value(18), "worker": "w2"}]
    rows[0]["options"] = {}
    for mode in ("active", "frequency", "random"):
        indices = run.sequence(rows, mode, 3)
        assert len(indices) == 6 and set(indices) == set(range(1, 7))
        assert run.sequence(rows, mode, 3) == indices
