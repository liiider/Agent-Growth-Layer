import pytest

from scripts.value import panel_study as panel
from scripts.value.decisions import Row


def one(k: str, sign: str) -> Row:
    return {"workflow": "abc", "id": k, "role": "linked", "signs": {"start": sign}}


def test_scheduled_case_uses_same_real_sdk_and_isolated_role_when_requested():
    pool = [one("a", "lt"), one("b", "gt"), one("c", "lt")]
    tasks = [one("d", "lt"), {**one("e", "gt"), "role": "direct"}]
    labels = {"a": "left", "b": "right", "c": "left"}
    chosen = ["a", "b", "c"]
    assert panel.evaluate(pool, tasks, chosen, labels)[0] == ["left", "right"]
    assert panel.evaluate(pool, tasks, chosen, labels, own=True)[0] == ["left", None]
    assert panel.evaluate(pool, tasks, chosen[:2], labels)[0] == [None, None]
    with pytest.raises(ValueError):
        panel.evaluate(pool, tasks, ["d"], labels)
    with pytest.raises(ValueError):
        panel.evaluate(pool, pool, chosen, labels)


def test_synthetic_complaint_can_invalidate_a_proposal_from_outside_the_panel():
    pool = [one("a", "lt"), one("b", "gt"), one("c", "lt"), one("d", "gt")]
    tasks = [one("e", "gt")]
    labels = {"a": "left", "b": "right", "c": "left", "d": "right", "e": "right"}
    result = panel.stress(pool, tasks, ["a", "b", "c"], list("abcd"), labels)
    assert result == {"events": 4, "observed": 3, "full_changed": 4, "panel_changed": 3,
                      "full_impact": 4, "panel_impact": 3, "missed_plan": 1, "missed_output": 1,
                      "full_new_error": 0, "panel_new_error": 0}
    assert labels["a"] == "left"


def test_recall_gate_checks_both_roles_and_no_inversion():
    full = {"correct": 100, "wrong": 0, "roles": {"direct": [90, 0], "linked": [10, 0]}}
    group = {"correct": 96, "wrong": 0, "roles": {"direct": [87, 0], "linked": [9, 0]}}
    assert panel.enough(group, full, 40, 80, 0)
    for other in ({**group, "roles": {"direct": [88, 0], "linked": [8, 0]}},
                  {**group, "correct": 94}, {**group, "wrong": 1}):
        assert not panel.enough(other, full, 40, 80, 0)
    assert not panel.enough(group, full, 40, 79, 0)
    assert not panel.enough(group, full, 40, 80, 1)
