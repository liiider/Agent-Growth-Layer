import pytest

from scripts.value.decisions import Row
from scripts.value.peer_trial import gate, identifier, selections


def test_public_document_order_and_offer_recount_are_independent_of_task_ties():
    assert identifier(2) < identifier(10)
    log = [{"i": 1, "choice": "a", "priority": 98}, {"i": 2, "choice": "b", "priority": 90}]
    assert selections(log, log[::-1]) == 2
    assert selections(log, [log[0], {"i": 3, "choice": "c", "priority": 90}]) == 1
    for bad in ({"i": 3, "choice": "c", "priority": 89},
                {"i": 2, "choice": "c", "priority": 90}):
        with pytest.raises(ValueError):
            selections(log, [log[0], bad])
    with pytest.raises(ValueError):
        selections(log, log[:1])


def test_live_inbox_requires_retrieval_improvement_and_permission_checks():
    baseline = {"all5": .85, "recall5": .95}
    candidate = {"all5": .88, "recall5": .95}
    assert gate(baseline, candidate, 175, 250, 0)
    assert not gate(baseline, candidate, 0, 0, 0)
    assert not gate(baseline, candidate, 175, 250, 1)
    assert not gate(baseline, candidate, 174, 250, 0)
    assert not gate(baseline, {**candidate, "all5": .879}, 190, 250, 0)
    assert not gate(baseline, {**candidate, "recall5": .94}, 190, 250, 0)


def test_index_measurement_rejects_different_models_sources_scores_or_unsafe_claims():
    from copy import deepcopy

    from scripts.value.peer_trial import lookup_change

    trace: Row = {
        "positions": [[1, 2], [3]],
        "summary": {"unauthorized": 0},
        "log": [
            {"queue": [i], "us": 500, "proofs": [{"missed": False, "id": f"old-{i}"}],
             "artifact": "a", "history": 3, "retired": 4, "unauthorized": 0}
            for i in range(5)
        ],
    }
    after = deepcopy(trace)
    for i, row in enumerate(after["log"]):
        row["us"] = 100 * (i % 3 + 1)
        row["proofs"][0]["id"] = f"new-{i}"
    result = lookup_change(trace, after)
    assert result["signal"] and result["median"] == 2.5
    after["log"][2]["us"] = 600
    assert not lookup_change(trace, after)["signal"]
    for change in ({"queue": [9]}, {"artifact": "b"}, {"retired": 0}, {"us": 0},
                   {"proofs": []}, {"unauthorized": 1}):
        bad = deepcopy(after)
        bad["log"][1].update(change)
        with pytest.raises(ValueError):
            lookup_change(trace, bad)
    with pytest.raises(ValueError):
        lookup_change(trace, {**after, "positions": [[1], [3]]})
