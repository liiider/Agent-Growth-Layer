from itertools import combinations

import pytest

from scripts.value import review_panel as rp
from scripts.value.decisions import Row


def row(k, start, end="eq", wf="one") -> Row:
    return {"id": str(k), "role": "direct", "workflow": wf, "signs": {"start": start, "end": end}}


def test_keep_evidence_for_a_direction_and_explicitly_test_disagreement():
    group = [row(1, "lt", "lt"), row(2, "gt", "gt"), row(3, "lt", "lt"),
             row(4, "gt", "lt"), row(5, "eq", "lt"), row(6, "gt")]
    needed = rp.required(group, contrast=True)
    assert sum(needed.values()) == 14
    selected = rp.cover(group, {q["id"]: q["id"] for q in group}, contrast=True)
    assert {"4", "5", "6"} <= {q["id"] for q in selected}
    assert rp.satisfied(selected, needed)
    for index in range(len(selected)):
        assert not rp.satisfied(selected[:index] + selected[index+1:], needed)
    assert rp.minimum(group) == next(
        n for n in range(7) if any(rp.satisfied(list(s), needed) for s in combinations(group, n))
    )


def test_threshold_stays_two_sided_and_never_borrows_a_second_workflow():
    small = [row(1, "lt"), row(2, "gt")]
    skewed = [row(i, "lt") for i in range(6)]
    assert not rp.required(small, contrast=True)
    assert not rp.required(skewed, contrast=True)
    assert rp.minimum(skewed) == 0
    assert rp.sequences([*small, row(3, "lt", wf="two")], 0)["panel"] == []
    with pytest.raises(ValueError):
        rp.sequences([*small, row(1, "lt", wf="two")], 0)
    with pytest.raises(ValueError):
        rp.sequences([{**small[0], "winner": "left"}], 0)


def test_no_duplicate_questions_and_no_partial_credit_for_an_over_budget_workflow():
    group = [row(1, "lt", "lt"), row(2, "gt", "gt"), row(3, "lt", "lt"),
             row(4, "gt", "lt"), row(5, "eq", "lt"), row(6, "gt")]
    other = [row(7, "lt", wf="two"), row(8, "lt", wf="two"), row(9, "gt", wf="two")]
    book = rp.sequences(group + other, 0)
    assert rp.pick(book, "panel", 3) == [q for q in book["panel"][-1]]
    assert set(rp.pick(book, "panel", 3)) == {"7", "8", "9"}
    assert book == rp.sequences((group + other)[::-1], 0)
    for key in rp.METHODS:
        ids = rp.pick(book, key, 6)
        assert len(set(ids)) == len(ids) <= 6
        if key != "panel":
            assert len(ids) == 6
    assert rp.pick(book, "panel", 2) == []
    with pytest.raises(ValueError):
        rp.pick(book, "panel", True)
