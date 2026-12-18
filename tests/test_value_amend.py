from dataclasses import replace

import pytest
from agent_growth import GrowthEngine

from scripts.value.amend import assignments, fit_cell, measure, reviewed, supports
from scripts.value.candidates import Pool
from scripts.value.ranking import Entry


def history():
    pool = Pool(tuple(range(9)), tuple((float(i),) for i in range(9)),
                {"raw": list(range(9)), "linked": list(reversed(range(9)))})
    return [Entry(pool, frozenset({1, 2, 7}), i % 5) for i in range(120)]


def test_omission_replacement_preserves_tasks_and_effective_label_count():
    past = history()
    past[0] = replace(past[0], gold=frozenset([8]))
    past[1] = replace(past[1], gold=frozenset([2]))
    eligible = supports(past, "raw")
    assert len(eligible) == 119 and 0 not in eligible
    choices, changes = assignments(eligible)
    assert changes["n5"] == 5 and changes["n20"] == changes["alternate"] == 20
    assert changes["all"] == 118 and changes["blind50"] in (49, 50)
    assert all(set(group) == set(eligible) for group in choices.values())
    assert all(choices["all"][i] == 7 for i in range(2, 120))
    assert not any(x == 7 for x in choices["alternate"].values())
    assert (choices, changes) == assignments(eligible)


def test_real_approval_commits_one_new_positive_and_withdrawal_removes_authority(tmp_path):
    engine = GrowthEngine(tmp_path / "workflow.db")
    data = history()[:2]
    verified, proof, retract = reviewed(engine, "locomo", 3, "raw", "raw", data, {0: 7, 1: 7})
    assert verified == {0: 7, 1: 7}
    assert len(proof) == 2 and all(r["blocked"] and r["missed"] for r in proof)
    assert retract() == 2


def test_fits_have_identical_training_pools_with_no_targets_and_recount_rejects_drift():
    data = history()
    records = [{"needed": 3, "available": 3, "fold": r.fold,
                "positions": {"raw": [2, 3, 8]}} for r in data]
    plans = [{"fixed": "raw"} for _ in range(5)]

    def fit(training, targets):
        assert len(training) == 72 and len(targets) == 24
        assert all(len(r.gold) == 1 for r in training)
        assert all(not hasattr(r, "gold") for r in targets)
        return [[1, 2, 7] for _ in targets], {}

    results = fit_cell(data, "locomo", "fixed", plans, fit=fit)
    report = measure(records, "fixed", plans, results, require_proof=False)
    assert report["arms"]["n20"]["all5"] == 1 and not report["signal"]
    assert report["changes"]["n20"] == 100
    results["log"][1]["count"] += 1
    with pytest.raises(ValueError):
        measure(records, "fixed", plans, results, require_proof=False)
