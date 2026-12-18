import pytest

from benchmark.calibration import ORDERS
from scripts.value.decisions import cells, public
from scripts.value.efficiency import apply_gate, expectations, rule_deltas, should_advance


def test_error_sensitivity_is_only_an_arithmetic_estimate():
    rows = expectations(216, 14400)
    assert len(rows) == 20
    for row in rows:
        if row["coverage"] == 0:
            assert row["expected_accuracy"] == 0.75 and row["calls"] == 288
        if row["coverage"] == 1 and row["field_error"] == 0.10:
            assert row["expected_accuracy"] == 0.9 and row["input_tokens"] == 0
        if row["coverage"] == 0.5 and row["field_error"] == 0:
            assert row["expected_accuracy"] == 0.875 and row["input_tokens"] == 7200
    for correct in (-1, 289):
        with pytest.raises(ValueError):
            expectations(correct, 10)


def test_costs_include_fresh_embeddings_even_when_skipping_generation():
    cases = public()
    all_correct = {k: g for k, _, g in cells(cases)}
    fallback = {k: "defer" for k in all_correct}
    before = {k: {"input_tokens": 5, "elapsed_us": 300} for k in all_correct}
    routes = {
        key[:2]: {"direct": key[1] == 0, "action": pick, "us": 100, "tokens": 4}
        for key, pick in all_correct.items()
    }
    result = apply_gate(cases, routes, fallback, before)
    assert result["calls"] == 216 and result["correct"] == 72
    assert result["direct_errors"] == 0 and result["passed"]
    assert result["generation_us"] == 216 * 300
    assert result["embedding_us"] == 288 * 100 and result["embedding_tokens"] == 288 * 4
    first = cases[0]
    routes[(first["id"], 0)]["action"] = next(
        action for action in first["actions"]
        if action != all_correct[first["id"], 0, ORDERS[0]]
    )
    result = apply_gate(cases, routes, fallback, before)
    assert result["correct"] == 66 and result["direct_errors"] == 6
    assert not result["passed"]


def test_entire_rules_are_the_units_of_sensitivity_and_regressions_are_counted():
    sample = public()
    original = {k: g for k, _, g in cells(sample)}
    changed = {k: "defer" if k[0] == sample[0]["id"] else v for k, v in original.items()}
    metrics = rule_deltas(sample, original, changed)
    assert [metrics[k] for k in ("wins", "ties", "losses")] == [0, 11, 1]
    assert metrics["drop_one_pp"] == [-9.09, 0.0]
    assert metrics["gained"] == 0 and metrics["lost"] == 24
    reference = {"correct": 200, "exception": 90, "repeated": 12}
    good = {**reference, "correct": 215, "stable_rules": 6}
    assert should_advance(reference, good)
    assert not should_advance(reference, {**good, "stable_rules": 5})
    assert not should_advance(reference, {**good, "repeated": 13})
