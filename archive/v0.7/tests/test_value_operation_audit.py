import pytest

from scripts.value import operation_audit


def test_changed_operation_or_training_history_cannot_be_recounted_under_frozen_choices():
    one = {"first": "a" * 64, "check": "b" * 64, "other": "c" * 64}
    lock = operation_audit.seal(one)
    operation_audit.pin(lock, one)
    with pytest.raises(ValueError):
        operation_audit.pin(lock, {**one, "check": "a" * 64})
    with pytest.raises(ValueError):
        operation_audit.pin({**lock, "protocol": "changed"}, one)
    with pytest.raises(ValueError):
        operation_audit.seal({"first": "a" * 64})


def test_scoring_original_controls_requires_the_combination_itself_to_be_new():
    primary = {"arms": {
        "parts": {"correct": 90, "n": 100, "signal": True, "f1": .9, "unseen_exact": 5,
                  "replaced_wrong": 1, "input_saved": 50},
    }}
    primary["arms"].update({
        k: {**primary["arms"]["parts"], "correct": 85, "f1": .85}
        for k in ("expert", "whole", "own", "nearest", "w1", "w2", "w3", "w4")
    })
    assert operation_audit.first_gates(primary)["decomposition"]
    primary["arms"]["parts"]["unseen_exact"] = 4
    assert not operation_audit.first_gates(primary)["decomposition"]
    primary["arms"]["parts"]["unseen_exact"] = 5
    primary["arms"]["nearest"]["correct"] = 89
    assert not operation_audit.first_gates(primary)["decomposition"]
