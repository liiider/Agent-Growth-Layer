from pathlib import Path

import pytest
from agent_growth import GrowthEngine

from examples.team_standard import SCOPE, example


def test_demo_denies_missing_facts_and_leaves_the_isolated_skill_withdrawn(tmp_path):
    path = tmp_path / "example.db"
    data = example(path)
    assert data["simulation"] is True
    assert data["requested_field"] == "payment" and data["stale_blocked"]
    assert data["first"] == "check_ledger"
    assert data["before_review"] == "check_ledger"
    assert data["after_review"] == "route_to_specialist"
    assert data["exception"] == "check_payment"
    assert data["unknown"] is None and data["withdrawn"] is None
    assert data["lost_exam_role"] == "quality" and data["evidence_stopped"] is True
    assert data["corrected_runs"] == ["refund-1"]
    assert data["suggestions_to_review"] == ["refund-2", "only"]
    assert data["without_suggestion"] == ["missing"]
    assert data["original_revision"] != data["next_revision"]
    with pytest.raises(FileExistsError):
        example(path)
    book = GrowthEngine(path).standards(**SCOPE)
    assert book.pending_changes() is None
    assert book.trace("refund-1")["action"] == data["first"]
    assert book.trace("refund-1")["role_exams"] is True
    assert book.trace("refund-2")["role_exams"] is True
    report = book.evidence_impact("v2-quality-mixed")
    assert report.withdrawal.reason == "source_unavailable"
    assert report.uses[0].revision == data["next_revision"]
    assert book.trace("after-loss")["reason"] == "unavailable"


def test_example_is_available_from_the_source_distribution():
    assert "include examples/team_standard.py" in Path("MANIFEST.in").read_text(encoding="utf8")
