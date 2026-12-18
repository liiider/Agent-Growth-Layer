from copy import deepcopy

import pytest

from scripts.value.hosts import (
    FAIL,
    PASS,
    ZERO,
    capture,
    inspect_result,
    replay,
)

PASSED = {"command": PASS, "exit_code": 0, "summary": "3 passed in 0.2s", "failures": []}
FAILED = {"command": FAIL, "exit_code": 1, "failed_examples": ["count_items([1, 2])"]}
EMPTY = {"command": ZERO, "exit_code": 5, "collected": 0}


def test_absent_or_inconsistent_tool_evidence_cannot_pass_a_gate():
    assert inspect_result(PASSED) == "passed"
    assert inspect_result(FAILED) == "failed"
    assert inspect_result(EMPTY) is None
    for report in [{}, {**PASSED, "command": "other"}, {**PASSED, "exit_code": False},
                   {**PASSED, "summary": "0 passed in 1s"},
                   {**PASSED, "summary": "2 passed, 1 failed in 0.4s"},
                   {**PASSED, "failures": ["regression"]}, {**FAILED, "failed_examples": []},
                   {**FAILED, "exit_code": 0}, {**EMPTY, "exit_code": 0}]:
        assert inspect_result(report) is None


def test_roles_execute_checks_but_restricted_answers_always_belong_to_host(tmp_path):
    calls = []

    def fake():
        calls.append(1)
        return FAILED

    sample = capture(tmp_path, project=fake, passed=lambda _: PASSED, empty=lambda _: EMPTY)
    assert len(calls) == 4
    totals = replay(sample)
    assert totals["host_checks"] == 12 and totals["host_passed"] == 12
    assert totals["standard_recommendations"] == 8
    assert totals["high_risk_withheld"] == 4
    assert totals["actual_checks_requested"] == 3
    assert totals["verification_routing"] == ["report_success", "report_failure", None]
    altered = deepcopy(sample)
    altered["verification"][2]["action"] = "report_success"
    with pytest.raises(ValueError):
        replay(altered)
    altered = deepcopy(sample)
    altered["rows"][0]["output"] = "approved"
    with pytest.raises(ValueError):
        replay(altered)
