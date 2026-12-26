"""Do not confuse questions, role incidence and actual downstream suggestions."""

import pytest

from scripts.value import withdrawal


def standard():
    return {
        "evidence": [{"source": "lesson"}],
        "tests": [
            {"evidence": "missing", "value": None, "role": "first"},
            {"evidence": "choice", "value": "lt", "role": "second"},
        ],
    }


def test_map_checks_teaching_missing_and_individual_role_proofs():
    rule = standard()
    assert withdrawal.sources(rule) == {
        "lesson": ("teaching", None), "missing": ("exam", "first"), "choice": ("exam", "second"),
    }
    assert withdrawal.target(rule, "exam") == "choice"
    assert withdrawal.target(rule, "teaching") == "lesson"
    with pytest.raises(ValueError):
        withdrawal.target(rule, "mistyped")
    rule["tests"][1]["evidence"] = "lesson"
    with pytest.raises(ValueError):
        withdrawal.sources(rule)


def test_empty_and_unknown_only_standards_still_require_attention():
    records = {
        "A": {"suggested": ["x"], "unknown": ["y"]},
        "B": {"suggested": [], "unknown": ["z"]},
        "C": {"suggested": [], "unknown": []},
    }
    result = withdrawal.controls(records, "exam")
    assert result["teaching_missed"] == 3 and result["unrelated"] == 6
    assert result["no_suggestion"] == 2 and result["no_receipt"] == 1
    assert result["matched"] == 1 and result["unknown"] == 2
    assert withdrawal.controls(records, "teaching")["teaching_missed"] == 0
