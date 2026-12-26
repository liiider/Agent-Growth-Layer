from pathlib import Path
from typing import Any

import pytest
from agent_growth import GrowthEngine

from scripts.value.queue_answers import qualify
from scripts.value.queue_study import isolate, validate_release


def metrics() -> dict[str, Any]:
    return {
        "arms": {k: {"em": v, "f1": 0.62} for k, v in zip("VSM", (0.47, 0.48, 0.50), strict=True)},
        "impact": {"V": {"double_harm": 0}, "S": {"double_harm": 1}},
    }


def test_operating_signal_is_stricter_than_a_gain_over_displayed_clicks():
    assert qualify(metrics())
    data = metrics()
    data["impact"]["S"]["double_harm"] = -1
    assert not qualify(data)
    for key, metric, value in (("V", "em", 0.48), ("S", "em", 0.485), ("S", "f1", 0.63)):
        data = metrics()
        data["arms"][key][metric] = value
        assert not qualify(data)


def test_release_tracks_each_approval_and_checks_one_loss_before_retracting_all(tmp_path: Path):
    engine = GrowthEngine(tmp_path / "replay.db")
    scope = {"agent_id": "sim_sources", "domain": "2wikimultihopqa", "intent": "fixed-0"}
    book = engine.confirmations(**scope)
    dependencies: list[dict[str, Any]] = []
    for i in range(2):
        user = f"worker_{i}"
        receipt = book.record(run_id=f"task-{i}", role="checker", actor=user, revision="d" * 64,
                              candidates=["a", "b"], shown=["a"])
        claim = book.confirm(receipt, actor=user, source="b", evidence=f"ref-{i}")
        book.approve(receipt, claim, reviewer="owner", event_id=f"ok-{i}")
        label, = book.approved(receipt, authorized=["b"])
        dependencies.append({"receipt": receipt, "label": label, "authorized": ["a", "b"]})
    release = isolate(engine, 0, "e" * 64, dependencies)
    validate_release(release, 2)
    second = dependencies[1]["receipt"]
    assert not book.approved(dependencies[0]["receipt"], authorized=["b"])
    assert len(book.approved(second, authorized=["b"])) == 1
    for key in ["current", "unauthorized_blocked", "quarantine_blocked", "affected"]:
        with pytest.raises(ValueError):
            validate_release({**release, key: False}, 2)
    with pytest.raises(ValueError):
        validate_release(release, 1)
