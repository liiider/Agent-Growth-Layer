import pytest

from scripts.value import onboard_report as report


def test_summary_rejects_a_missing_live_fold_or_empty_proof():
    record = {"receipts": {}}
    with pytest.raises(ValueError):
        report.summary(record)
    record["receipts"] = {str(i): {"proof": {}, "trace": {}} for i in range(5)}
    with pytest.raises(ValueError):
        report.summary(record)


def test_answer_line_preserves_quality_and_requires_net_improvement_on_all_questions():
    before = {"n": 600, "f1": 0.35}
    result = {"gain": 62, "loss": 2, "f1": 0.35}
    assert report.improved(before, result)
    assert not report.improved(before, {**result, "loss": 3})
    assert not report.improved(before, {**result, "f1": 0.34})
    assert not report.improved(before, {**result, "gain": 121, "loss": 61})
