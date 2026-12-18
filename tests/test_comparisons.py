"""The host only submits ordinal relations and independently verified outcomes."""

from typing import Any

import pytest
from agent_growth.comparisons import review_comparisons

SCOPE = {"workflow": "select.invoice", "revision": "b" * 64}


def history(*, tied=False) -> list[dict[str, Any]]:
    def row(i, sign, winner):
        signs = {"due": sign}
        if tied or i < 3:
            signs["created"] = sign
        return {**SCOPE, "run_id": f"task-{i}", "signs": signs, "winner": winner}

    return [row(0, "lt", "left"), row(1, "gt", "right"),
            row(2, "lt", "left"), row(3, "gt", "right")]


def test_find_one_field_without_requiring_the_next_tasks_verified_answer():
    items = history()
    plan = review_comparisons(items)
    assert plan == review_comparisons(items[::-1])
    assert plan.tasks == 4 and plan.support == 4
    assert [(op.field, op.direction) for op in plan.operations] == [("due", "min")]
    assert "task-0" not in plan.model_dump_json()
    assert plan.preview(**SCOPE, signs={"due": "lt", "created": "gt"}) == "left"
    assert plan.preview(**SCOPE, signs={"due": "gt"}) == "right"
    for signs in [{}, {"due": "eq"}, {"created": "lt"}]:
        assert plan.preview(**SCOPE, signs=signs) is None
    items[0]["run_id"] = "new"
    assert plan.history_sha256 != review_comparisons(items).history_sha256


def test_tied_explanations_must_all_apply_and_agree():
    items = history(tied=True)
    for item in items:
        item["signs"]["created"] = "gt" if item["signs"]["due"] == "lt" else "lt"
    plan = review_comparisons(items)
    assert [(op.field, op.direction) for op in plan.operations] == [
        ("created", "max"), ("due", "min"),
    ]
    assert plan.preview(**SCOPE, signs={"due": "gt", "created": "lt"}) == "right"
    assert plan.preview(**SCOPE, signs={"due": "gt", "created": "gt"}) is None
    assert plan.preview(**SCOPE, signs={"created": "gt"}) is None
    assert plan.preview(**SCOPE, signs={"created": "eq", "due": "lt"}) is None


def test_contradictions_missing_values_and_single_winner_examples_do_not_pass():
    items = history(tied=True)
    one_side = [{**items[0], "run_id": str(i)} for i in range(8)]
    for rows in [
        items[:2], one_side, [*items[1:], {**items[0], "winner": "neither"}],
        [*items[1:], {**items[0], "winner": "right"}],
        [{**item, "signs": {"due": "eq"}} for item in items],
    ]:
        plan = review_comparisons(rows)
        assert plan.operations == () and plan.support == 0
        assert plan.preview(**SCOPE, signs={"due": "gt"}) is None
    assert review_comparisons([*items[1:], {**items[0], "signs": {}}]).support == 3


def test_cannot_merge_versions_duplicate_tasks_or_preview_another_workflow():
    items = history()
    plan = review_comparisons(items)
    for observations in [[], [*items, items[1]]]:
        with pytest.raises(ValueError):
            review_comparisons(observations)
    across = [{**items[0], "run_id": str(i), "signs": {f"field_{i}": "gt"}}
              for i in range(17)]
    with pytest.raises(ValueError):
        review_comparisons(across)
    assert review_comparisons([{**items[0], "signs": {}}]).operations == ()
    for patch in [{"workflow": "other"}, {"revision": "a" * 64}]:
        with pytest.raises(ValueError):
            review_comparisons([{**items[0], **patch}, *items[1:]])
        with pytest.raises(ValueError):
            plan.preview(**{**SCOPE, **patch}, signs={"due": "lt"})


@pytest.mark.parametrize("patch", [
    {"run_id": ""}, {"revision": "text"}, {"winner": "1"}, {"winner": False},
    {"signs": {"left": -1}}, {"signs": {"a": "true"}}, {"signs": {"": "gt"}},
    {"signs": {"My bill": "gt"}}, {"signs": {"x" + str(i): "gt" for i in range(17)}},
    {"unverified": True},
])
def test_invalid_input_is_rejected(patch):
    items = history()
    with pytest.raises(ValueError):
        review_comparisons([{**items[0], **patch}, *items[1:]])
