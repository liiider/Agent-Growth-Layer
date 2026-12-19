import pytest

from scripts.value import allocation_report as report


def test_resource_pairing_keeps_budget_exhaustion_and_ties():
    baseline = {"a": "left", "b": None, "c": None, "d": "right", "e": "right"}
    proposed = {"a": None, "b": "left", "c": None, "d": "left", "e": "right"}
    assert report.changes(proposed, baseline) == {"extra": 1, "opposite": 1, "missing": 1}
    with pytest.raises(ValueError):
        report.changes(proposed, {"a": "left"})


def test_budget_decision_counts_all_seeded_allocations_and_the_better_simple_method():
    from scripts.value.verify import Checks

    record = Checks().read("allocation")
    cost = record["summary"]["0"]["costs"]["joint.60"]
    assert (cost["lessons"], cost["checks"], cost["total"]) == (153, 134, 287)
    result = report.count(record)
    assert result["vs"]["distinguish.60"] == 2 and result["vs"]["own.60"] == 5
    assert result["previous"] == 5
