from itertools import product

import pytest

from scripts.value import ceiling


def outcome(ok, cost, delay=None):
    return {"exact": ok, "input_tokens": cost, "elapsed_us": delay or cost}


def test_minimum_spending_matches_exhaustive_choice_for_each_target_accuracy():
    data = [
        {"a": outcome(True, 2), "b": outcome(False, 2), "c": outcome(True, 5)},
        {"a": outcome(False, 3), "b": outcome(False, 1), "c": outcome(False, 4)},
        {"a": outcome(False, 1, 100), "b": outcome(True, 5, 10), "c": outcome(False, 3)},
        {"a": outcome(True, 4, 1), "b": outcome(False, 2, 20), "c": outcome(True, 7)},
    ]
    for metric in ("input_tokens", "elapsed_us"):
        for count in range(len(data) + 1):
            costs = [sum(v[metric] for v in rows)
                     for rows in product(*(row.values() for row in data))
                     if sum(v["exact"] for v in rows) >= count]
            assert ceiling.floor_cost(data, count, metric) == min(costs, default=None)


def test_distinguish_reordering_current_material_from_a_memory_only_rescue():
    options = [
        {"A": outcome(True, 3), "B": outcome(False, 5), "M": outcome(False, 4)},
        {"A": outcome(False, 6), "B": outcome(True, 4), "M": outcome(False, 6)},
        {"A": outcome(False, 5), "B": outcome(False, 5), "M": outcome(True, 2)},
        {"A": outcome(False, 3), "B": outcome(False, 5), "M": outcome(False, 2)},
    ]
    report = ceiling.analyze(options, "AB")
    assert report["plain_any"] == 2 and report["any"] == 3
    assert report["only_added"] == 1 and report["all_missed"] == 1
    assert report["plain"]["arm"] == "A" and report["strong"]["arm"] == "M"
    assert report["strong"]["possible_accuracy"]
    assert not report["strong"]["possible_halving"]
    with pytest.raises(ValueError):
        ceiling.analyze(options + [{"A": outcome(False, 4)}], "AB")


def test_round_up_required_gain_and_compare_against_a_strong_fixed_reader():
    data = [{"F": outcome(i < 5, 25), "G": outcome(i < 6, 10)} for i in range(7)]
    report = ceiling.analyze(data, "F")
    assert not report["plain"]["possible_accuracy"]
    assert report["plain"]["possible_halving"]
    assert not report["strong"]["possible_halving"]
    assert report["strong"]["floor"]["input_tokens"] == 70
