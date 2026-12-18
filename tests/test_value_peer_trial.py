import pytest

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
