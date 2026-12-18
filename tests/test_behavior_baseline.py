import json
from pathlib import Path

import pytest

from scripts.behavior_baseline import measure, replay, run


def test_three_isolated_arms_and_real_command_evidence(tmp_path):
    destination = tmp_path / "baseline"
    report = run(destination)
    saved = json.loads((destination / "report.json").read_text(encoding="utf-8"))
    assert saved == report
    assert replay(saved) == report["summary"]
    assert len(report["rows"]) == 45
    assert all(state == "not_run" for state in report["model_runs"].values())
    for arm in ("raw", "fixed", "agl"):
        for scene in ("support", "coding", "enterprise"):
            stats = report["summary"][arm][scene]
            assert stats["pass_rate"]["denominator"] == 5
            assert stats["manual_edit_rate"]["rate"] is None
            assert stats["external_calls"] == 0
            assert stats["timeouts"] == stats["execution_failures"] == stats["unlinked"] == 0
    for row in report["rows"]:
        if row["arm"] == "agl":
            assert row["guidance_id"] and row["experience_id"]
            assert row["injected"] == row["returned"]
        else:
            assert not row["injected"] and not row["returned"]
    probe = next(
        r
        for r in report["rows"]
        if r["arm"] == "agl" and r["scenario"] == "coding" and r["phase"] == "new"
    )
    assert probe["execution"]["exit_code"] == 1
    assert probe["execution"]["command"].startswith("python -m doctest")
    assert "failed" in probe["output"]
    assert measure([probe])["pass_rate"]["rate"] == 1
    assert measure([{**probe, "execution": None}])["pass_rate"]["rate"] == 0
    assert measure([{**probe, "output": "Verified"}])["pass_rate"]["rate"] == 0
    assert report["summary"]["agl"]["support"]["recall_at_5"]["denominator"] == 3
    with pytest.raises(FileExistsError):
        run(destination)
    with pytest.raises(ValueError, match="incomplete"):
        replay({**report, "rows": report["rows"][:-1]})
    probe["injected"] = None
    assert replay(report)["agl"]["coding"]["unlinked"] == 1


def test_unknown_and_failed_runs_are_explicit():
    stats = measure(
        [
            {"error": "timeout"},
            {"error": "execution_failure"},
            {"error": "unlinked"},
        ]
    )
    assert stats["timeouts"] == stats["execution_failures"] == stats["unlinked"] == 1
    assert stats["pass_rate"] == {"numerator": 0, "denominator": 0, "rate": None}
    assert stats["repeat_error_rate"]["rate"] is None


def test_other_failure_is_not_counted_as_an_error_recurrence():
    row = {
        "arm": "raw",
        "scenario": "coding",
        "phase": "transfer",
        "output": "All passed",
        "execution": {"exit_code": 1, "failed_examples": ["counter"]},
        "corrections": 0,
        "target": None,
        "manual_edit": None,
        "context_bytes": 10,
    }
    stats = measure([row])
    assert stats["repeat_error_rate"]["rate"] == 0
    assert stats["pass_rate"]["rate"] == 0
    assert stats["other_retry_errors"] == 1


def test_checked_in_baseline_recomputes():
    path = Path("docs/testing/v0.3.1/behavior-baseline.json")
    report = json.loads(path.read_text(encoding="utf-8"))
    assert replay(report) == report["summary"]
