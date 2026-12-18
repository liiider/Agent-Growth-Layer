import json

import pytest

from scripts.value.verify import audit, check_manifest, require_result


def test_changed_summary_dropped_capture_and_changed_metadata_fail():
    with pytest.raises(ValueError):
        require_result({"summary": {"correct": 10}}, {"correct": 9})
    sample = {"protocol": "public-check-1", "files": {"small": "a" * 64}, "results": {}}
    check_manifest(sample, json.loads(json.dumps(sample)))
    for edit in ({"files": {}}, {"protocol": "different"}, {"results": {"correct": 0}}):
        with pytest.raises(ValueError):
            check_manifest(sample, {**sample, **edit})


def test_recount_two_small_models_and_isolated_handover_without_models_or_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Unexpected network call")

    monkeypatch.setattr("socket.socket.connect", deny)
    result = audit(("small", "workflow"))
    assert set(result["files"]) == {"memory", "semantic", "facts", "qwen", "gemma",
                                    "handover", "batches", "contributors", "hosts"}
    assert result["results"]["small"]["choices"] == 1728
    assert result["results"]["small"]["same_prompt_disagreements"] == 0
    assert result["results"]["workflow"]["unauthorized"] == 0
    assert result["results"]["workflow"]["jobs"] == 240


def test_saved_positions_and_control_replay_uses_no_optional_training_packages(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Unexpected training package or source loader")

    monkeypatch.setattr("scripts.value.ranking.import_module", reject)
    monkeypatch.setattr("scripts.value.transfer_evidence.load_inputs", reject)
    result = audit(("retrieval",))
    assert result["results"]["retrieval"]["scored"] == 4997
    assert result["results"]["retrieval"]["strong"] == ["locomo"]
    assert result["results"]["retrieval"]["broad"] is False
    assert result["results"]["retrieval"]["eligible_cost_calls"] == 1700
    assert len(result["files"]) == 5
