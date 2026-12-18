from pathlib import Path

import pytest
from agent_growth import GrowthEngine

from examples.reviewed_sources import SCOPE, example, original


def test_one_missing_reference_can_be_reviewed_and_stopped_on_a_new_run(tmp_path):
    path = tmp_path / "experience.db"
    result = example(path)
    assert result["simulation"] is True
    assert result["suggested_for_review"] == "ledger"
    assert result["without_permission"] == 0
    assert result["repeat_suggestions"] == 0
    assert result["pending"] == 1
    assert result["before"] == result["restricted"] == result["revoked"]
    assert "ledger" not in result["revoked"]
    assert result["reviewed"] == ["ledger", "policy"]
    assert result["matched"] == 1
    assert result["artifact_allowed"] is True
    assert result["after_permission_loss"] is False
    assert result["after_withdrawal"] is False
    assert result["affected_artifacts"] == [result["artifact"]]
    assert not GrowthEngine(path).confirmations(**SCOPE).approved(
        original(GrowthEngine(path)), authorized=["ledger"],
    )
    with pytest.raises(FileExistsError):
        example(path)
    assert "include examples/reviewed_sources.py" in Path("MANIFEST.in").read_text(encoding="utf8")
