from copy import deepcopy
from pathlib import Path

import pytest

from benchmark.audit import check_contrasts, independent_score, validate_trials
from benchmark.growth import load_cases
from benchmark.transfer import compare, experiment


def sample(tmp_path: Path):
    case = load_cases()[0]
    return experiment([case], lambda *_: case.default, lambda *_: case.default,
                      tmp_path / "input.db")


def test_blind_application_wins_by_count_but_not_under_equal_weights(tmp_path):
    rows = sample(tmp_path)
    case = load_cases()[0]
    for probe in rows[0]["probes"]:
        probe["arms"]["E"]["action"] = case.target
    result = independent_score(rows, "A", "E")
    assert result["all"]["delta_pp"] == 33.33
    assert result["balanced_pp"] == 0
    assert result["strict"] == 0
    assert result["exception"]["losses"] == 1
    assert result["fixed"] == 2
    rows[0]["probes"][2]["arms"]["E"]["action"] = case.default
    result = independent_score(rows, "A", "E")
    assert result["balanced_pp"] == 50
    assert result["strict"] == 1


def test_independent_score_rejects_bad_counts_and_incomplete_pairs(tmp_path):
    rows = sample(tmp_path)
    case = load_cases()[0]
    rows[0]["probes"][0]["arms"]["E"]["action"] = next(
        key for key in case.actions if key not in {case.default, case.target}
    )
    diff = compare(rows, "A", "E")
    check_contrasts(rows, {"E-A": diff})
    assert independent_score(rows, "A", "E")["fixed"] == 0
    assert independent_score(rows, "A", "E")["balanced_pp"] == 0
    diff["transfer"]["wins"] = 1
    with pytest.raises(ValueError):
        check_contrasts(rows, {"E-A": diff})
    rows[0]["probes"][0]["arms"]["E"]["action"] = None
    with pytest.raises(ValueError):
        independent_score(rows, "A", "E")


def test_audit_detects_tampering_before_computing_lift(tmp_path):
    rows = sample(tmp_path)
    case = load_cases()[0]
    validate_trials(rows, "ABCES", {case.id})
    with pytest.raises(ValueError):
        validate_trials(rows, "ABCES")
    with pytest.raises(ValueError):
        validate_trials(rows * 2, "ABCES", {case.id})
    for key in ("status", "codes", "expected", "action", "error", "call", "prompt_sha256"):
        corrupted = deepcopy(rows)
        row = corrupted[0]
        p = row["probes"][0]
        if key == "status":
            row.update(status="correct", probes=[])
        elif key in ("codes", "expected"):
            p[key] = "bad"
        else:
            p["arms"]["E"][key] = "bad"
        with pytest.raises(ValueError):
            validate_trials(corrupted, "ABCES", {case.id})


def test_calibration_no_hint_and_full_order_balance():
    from benchmark.calibration import ORDERS, bank, task_text

    assert len(ORDERS) == len(set(ORDERS)) == 6
    cases = bank()
    assert len(cases) == 12
    for case in cases:
        assert len({p["task"] for p in case["probes"]}) == 4
        for p in case["probes"]:
            positions = []
            for order in ORDERS:
                text, mapping = task_text(case, p, order)
                assert "常规操作为" not in text and case["correction"] not in text
                assert case["initial"] not in text
                assert set(mapping.values()) == set(case["actions"])
                positions.append(next(k for k, v in mapping.items() if v == p["gold"]))
            assert [positions.count(c) for c in "ABC"] == [2, 2, 2]


def test_calibration_can_disprove_learning_and_flag_lost_trials(tmp_path):
    from benchmark.calibration import bank, collect, score

    case = bank()[0]
    calls = []

    def fixed_letter(prompt, mapping):
        calls.append(prompt)
        return mapping["A"]

    trials = collect([case], fixed_letter, tmp_path / "frozen.db")
    assert len(calls) == 4 * 6 * 5
    stats = score([case], trials)
    assert stats["E"]["balanced_pct"] == 33.33
    assert stats["E"]["stable_correct"] == 0
    assert stats["E-S"]["balanced_pp"] == 0
    for t in trials:
        t["arms"]["S"]["action"] = case["default"]
        t["arms"]["E"]["action"] = case["target"]
    assert score([case], trials)["E-S"]["balanced_pp"] == 0
    for t in trials:
        t["arms"]["E"]["action"] = case["probes"][t["index"]]["gold"]
    result = score([case], trials)
    assert result["E-S"]["balanced_pp"] == 50
    assert result["E"]["stable_correct"] == 4
    assert result["E"]["rules_passed"] == 1
    for bad in (trials[:-1], trials + trials[:1]):
        with pytest.raises(ValueError):
            score([case], bad)
    broken = deepcopy(trials)
    broken[0]["arms"]["A"]["prompt_sha256"] = "history"
    with pytest.raises(ValueError):
        score([case], broken)
    mixed = deepcopy(trials)
    mixed[0]["snapshot"]["hints"]["A"] = case["correction"]
    with pytest.raises(ValueError):
        score([case], mixed)
    trials[0]["arms"]["E"]["action"] = None
    with pytest.raises(ValueError):
        score([case], trials)
