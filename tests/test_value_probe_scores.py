import pytest

from scripts.value import probe_scores as s
from scripts.value import probes


def test_difference_count_includes_new_groups_and_missing_truth_on_prior_review():
    item = {"id": "a", "workflow": "k", "signs": {"start": "lt"}, "role": "direct"}
    past = [{**item, "id": "history"}]
    batch = [item, {**item, "id": "b"}, {**item, "workflow": "new", "id": "c"}]
    truths = dict(a="left", b="left", c="left", history="neither")
    evidence = s.differences(batch, past, truths)
    all_results = s.sensitivity(evidence, ["history"])
    assert all_results["actions"] == {
        "total": 33, "seen": 22, "detected": 22, "pairs": 22, "tested": 11,
    }
    assert all_results["correctness"] == {
        "total": 18, "seen": 0, "detected": 0, "pairs": 12, "tested": 0,
    }
    empty = s.sensitivity(evidence, [])
    assert not empty["actions"]["detected"] and empty["actions"]["total"] == 33
    with pytest.raises(ValueError):
        s.sensitivity(evidence, ["a"])


def test_after_unreviewed_new_information_a_new_case_still_counts_in_the_total():
    rows = [{"id": "a", "role": "linked"}, {"id": "b"}, {"id": "c", "role": "direct"}]
    picked = {"a": "left", "b": None, "c": "right"}
    report = s.direct(rows, picked, {"a": "left", "c": "neither"})
    assert report["correct"] == 1 and report["wrong"] == 1
    assert report["n"] == 3 and report["abstained"] == 1
    assert report["roles"]["linked"] == [1, 0] and report["roles"]["direct"] == [0, 1]
    with pytest.raises(ValueError):
        s.direct(rows, {"a": "left"}, {"a": "left", "c": "neither"})


def test_weighting_must_beat_even_the_strongest_control_at_the_same_budget():
    metrics = {}
    for i in range(5):
        group = {}
        for method in probes.METHODS:
            for n in (10, 20):
                high = method == "weighted" or (i < 2 and method == "uniform" and n == 20)
                value = {"total": 100, "detected": 95 if high else 90}
                group[f"{method}.{n}"] = {"actions": value, "correctness": value}
        metrics[str(i)] = group
    result = s.compare_coverage(metrics)
    assert result["both"] and result["halved"] and not result["increment"]
    assert result["large"] == [False, False, True, True, True]
