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


def test_offline_recount_keeps_permutations_and_repeat_reviews_separate(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Recount requires only published selections")

    monkeypatch.setattr("socket.socket.connect", reject)
    monkeypatch.setattr("scripts.value.ranking.import_module", reject)
    monkeypatch.setattr("scripts.value.transfer_evidence.load_inputs", reject)
    part = audit(("matched", "queues", "recipient", "drafts", "single", "challenge"))
    results = part["results"]
    assert len(part["files"]) == 13
    assert results["matched"]["verified_and_withdrawn"] == 1000
    assert results["queues"]["reviewed"] == 1250 and results["queues"]["verified"] == 370
    assert results["queues"]["signal"] == ["2wikimultihopqa"]
    claims = results["queues"]["exposure"]["2wikimultihopqa"]["shown"]
    assert claims["distinct"] == 162 and claims["useful"] == 118
    assert results["recipient"]["sdk"] == 288 and not results["recipient"]["facts"]
    assert results["drafts"]["choices"] == 2736
    assert not results["drafts"]["cleared_normal_and_stress"]
    assert not results["drafts"]["stable_preferences"]
    assert results["challenge"]["conditions"] == 26
    assert results["single"]["stable"] == []
    same = results["single"]["selection"]["strong"]["strong"]
    assert same["forward"]["correct"] == pytest.approx(124 + 2 / 36)
    assert same["reverse"]["correct"] == pytest.approx(130 + 12 / 36)


def test_adding_another_roles_corrections_retains_losses_and_matching_baselines():
    from scripts.value.verify import Checks

    results = audit(("roles", "donors"))["results"]
    assert not any(results["roles"]["broad"].values())
    assert results["donors"]["recipients"] == results["roles"]["roles"] == 19
    assert results["donors"]["comparisons"] == 81
    data = Checks().read("donors")["summary"]
    sample = data["2wikimultihopqa"]["bridge_comparison"]["bridge_comparison"]
    assert sample["alone"] == {"gained": 45, "lost": 3, "net": 42}
    assert sample["to_own"] == {"gained": 11, "lost": 7, "net": 4}
    deltas = [group[k]["to_own"] for rows in data.values() for k, group in rows.items()]
    assert sum(t["gained"] for t in deltas) == 44
    assert sum(t["lost"] for t in deltas) == 38


def test_shared_dependencies_recount_once_per_audit_and_are_fresh_next_time(monkeypatch):
    from scripts.value.verify import Checks

    seen = []
    monkeypatch.setattr(Checks, "sources", lambda self: seen.append("sources") or {"ok": True})
    monkeypatch.setattr(Checks, "speaker", lambda self: self.run("sources"))
    for _ in range(2):
        result = audit(("speaker", "sources"))
        assert result["results"] == {"speaker": {"ok": True}, "sources": {"ok": True}}
    assert seen == ["sources", "sources"]
    with pytest.raises(ValueError):
        Checks().run("read")


def test_default_check_only_reports_totals_but_groups_retain_details(monkeypatch, capsys, tmp_path):
    import sys

    from scripts.value import verify

    example = {"files": {"a": "digest"}, "results": {"votes": {"exact": 99}}}
    monkeypatch.setattr(verify, "audit", lambda groups: example)
    monkeypatch.setattr(verify, "RESULTS", tmp_path)
    (tmp_path / "manifest.json").write_text(json.dumps(example), encoding="utf8")
    monkeypatch.setattr(sys, "argv", ["verify"])
    verify.main()
    message = capsys.readouterr().out
    assert "manifest verified" in message and "99" not in message
    monkeypatch.setattr(sys, "argv", ["verify", "--group", "votes"])
    verify.main()
    assert json.loads(capsys.readouterr().out.splitlines()[-1]) == example["results"]


def test_archive_has_a_fixed_scope_instead_of_skipping_missing_files():
    from scripts.value.verify import ARCHIVED, DEFERRED, GROUPS, RESULTS

    assert not (set(ARCHIVED) & set(DEFERRED))
    assert len(ARCHIVED) == 43 and len(DEFERRED) == 15
    assert set(ARCHIVED) | set(DEFERRED) == set(GROUPS)
    result = json.loads((RESULTS / "manifest.json").read_bytes())
    assert audit.__defaults__ == (ARCHIVED,)
    assert set(result["files"]) >= {"work-results", "daily", "source-turns"}
    assert set(result["results"]) == set(ARCHIVED)
    assert result["results"]["ready"]["passed"] is False
    assert result["results"]["votes"]["memory"]["arms"]["R"]["exact"] == 238
    assert result["results"]["daily"]["direct"]["2wikimultihopqa"]["strict"] == 20
