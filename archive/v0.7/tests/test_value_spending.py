from itertools import product

import pytest

from scripts.value import spending as s


def test_joint_allocation_costs_and_achievable_cap_agree_with_an_exhaustive_check():
    groups = [{"direct": 10, "linked": 3}, {"direct": 8}, {}, {"linked": 14, "direct": 10}]
    expected = {}
    opts = [[(), *s.subsets(group)] for group in groups]
    for choices in product(*opts):
        used = sum(s.price(c) for c in choices)
        score = sum(group[r] for group, keys in zip(groups, choices, strict=True) for r in keys)
        expected[used] = max(expected.get(used, 0), score)
    got = s.frontier(groups)
    assert {price: plan[0] for price, plan in got.items()} == expected
    assert expected[7] == expected[10] == 24
    assert s.best(got, 6)[0] == 5 and s.best(got, 11)[0] == 7
    assert s.shared(got, s.frontier([{"direct": 2}] * 4), 16) == 15
    with pytest.raises(ValueError):
        s.best(got, -1)


def test_high_volume_roles_can_be_selected_without_being_forced_to_fund_the_other_role():
    groups = [{"direct": 20, "linked": 1}, {"direct": 10}]
    frontier = s.frontier(groups)
    for chooser in (s.best(frontier, 10), s.greedy(groups, 10)):
        cost, roles = chooser
        assert cost == 10 and roles == (("direct",), ("direct",))
    assert s.best(frontier, 12) == s.greedy(groups, 12) == (12, (("direct", "linked"), ("direct",)))


def test_incomplete_fields_and_train_exam_overlap_do_not_inflate_the_estimate():
    group = [{"id": str(i), "role": "direct" if i < 5 else "linked",
              "workflow": "match", "signs": {"start": "lt" if i % 2 else "gt"}}
             for i in range(7)]
    assert s.value(group, ["0", "1", "2"]) == {"direct": 5, "linked": 2}
    assert s.value(group, ["0", "1", "6"]) == {"direct": 5}
    assert s.value(group, ["0", "2", "4"]) == {}
    with pytest.raises(ValueError):
        s.value(group, ["0", "1", "0"])
