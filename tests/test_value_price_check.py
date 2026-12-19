import pytest

from scripts.value import price_check, spending


def test_requiring_exact_spend_excludes_the_second_eligible_role():
    weights = [{"direct": 40, "linked": 37}, {"direct": 28}, {"linked": 21}]
    joint = spending.frontier(weights)
    own = spending.frontier([{"direct": 40}, {"linked": 37}, {"direct": 28}])
    price = spending.shared(joint, own, 15)
    assert price == 15
    exact = price, joint[price][1]
    assert price_check.pairs(exact) == 0
    assert price_check.pairs(spending.best(joint, price)) == 1
    assert spending.best(joint, price)[0] == 12
    assert joint[price][0] == 89 and joint[12][0] == 105


def test_exclude_bad_prices_and_unexpected_roles_per_workflow():
    with pytest.raises(ValueError):
        price_check.pairs((5, (("direct", "linked"),)))
    with pytest.raises(ValueError):
        price_check.pairs((9, (("direct", "linked", "extra"),)))


def test_group_statistics_count_verified_cost_and_keep_old_negative_comparison():
    result = {"correct": 119, "wrong": 0, "reserve": [30], "paid": [29], "pairs": 0}
    exact = {**result, "correct": 112}
    trial = {"isolated": result, "matched": exact, "bounded": {**result, "correct": 129}}
    other = {**trial, "bounded": {**result, "paid": [30], "correct": 135}}
    metrics = price_check.metrics([trial, other])
    assert metrics["matched"]["net"] == -7
    assert metrics["bounded"]["net"] == 13
    assert metrics["bounded"]["wins"] == 1
    assert metrics["bounded"]["cost_delta"] == .5
