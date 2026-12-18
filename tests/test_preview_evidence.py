"""Offline integrity checks for published evidence. Tests never run a local model."""

import copy
import json
from pathlib import Path

import pytest


def test_lossless_choice_archive_rejects_a_changed_result_or_missing_order(tmp_path):
    from benchmark import calibration
    from scripts.calibration_archive import pack, restore

    cases = calibration.bank()[:1]
    trials = calibration.collect(cases, lambda _, codes: codes["A"], tmp_path / "fixture.db")
    raw = {"protocol": "calibration-v2", "files": {}, "trials": trials}
    archive = pack(raw, cases)
    assert restore(archive, cases) == raw
    assert len(archive["snapshots"]) == 4 and len(archive["trials"]) == 24
    assert archive["score"]["A"]["balanced_pct"] == 33.33
    for change in ("score", "action", "missing", "negative"):
        bad = copy.deepcopy(archive)
        if change == "missing":
            bad["trials"].pop()
        elif change == "action":
            bad["trials"][0]["arms"]["E"]["action"] = "foreign_action"
        elif change == "negative":
            bad["trials"][0]["snapshot"] = -1
        else:
            bad["score"]["E"]["balanced_pct"] = 100
        with pytest.raises(ValueError):
            restore(bad, cases)


def test_trial_is_linked_to_observations_and_keeps_approval_timing():
    from scripts.verify_preview import verify_trial

    trial = json.loads(Path("docs/testing/v0.5/project-trial.json").read_text(encoding="utf-8"))
    verify_trial(trial)
    for field in ("role", "version", "withdrawal", "execution", "scope", "decision", "run"):
        bad = copy.deepcopy(trial)
        if field == "role":
            bad["pre_task_human_approval"] = True
        if field == "scope":
            bad["maintainer_confirmation"]["scope"] = "Unrestricted"
        if field == "decision":
            bad["maintainer_confirmation"]["decision"] = "rejected"
        if field == "run":
            bad["maintainer_confirmation"]["run_id"] = "unrelated"
        if field == "version":
            bad["task_b"]["trace"]["sources"]["experiences"][0]["injected_rules"][0]["version"] = (
                "2"
            )
        if field == "withdrawal":
            bad["after"]["rules"].append(
                bad["task_b"]["trace"]["sources"]["guidance"][0]["rules"][0]
            )
        if field == "execution":
            bad["task_b"]["observations"][4]["exit_code"] = 1
        with pytest.raises(ValueError):
            verify_trial(bad)


def test_token_counts_are_recomputed_for_each_prompt():
    from scripts.prompt_tokens import summarize

    sample = [
        {"estimated": 200, "tokens": 180},
        {"estimated": 207, "tokens": 260},
        {"estimated": 218, "tokens": 2050},
    ]
    report = summarize(sample)
    assert report["p50"] == 260 and report["p95"] == 2050
    assert report["over_2048"] == 1 and report["estimate_over_2048"] == 0
    with pytest.raises(ValueError):
        summarize([{"estimated": 200, "tokens": -2}])


def test_tokens_must_match_the_retrieval_cases_and_each_other():
    from scripts.verify_preview import verify_tokens

    folder = Path("docs/testing/v0.5")
    qwen, gemma = [
        json.loads((folder / f"tokens-{model}.json").read_text(encoding="utf-8"))
        for model in ("qwen", "gemma")
    ]
    assert verify_tokens(qwen) == verify_tokens(gemma)
    for field in ("case", "estimated", "prompt_sha256"):
        changed = copy.deepcopy(qwen)
        row = changed["rows"]["size-1000/recency"][0]
        row[field] = 197 if field == "estimated" else "wrong"
        with pytest.raises(ValueError):
            verify_tokens(changed)


def test_public_summary_requires_the_complete_corpus_and_original_rankings():
    from scripts.verify_preview import verify_public

    report = json.loads(Path("docs/testing/v0.5/public-summary.json").read_text(encoding="utf-8"))
    verify_public(report)
    with pytest.raises(ValueError):
        verify_public(report, {**report, "datasets": {}})
    report["datasets"]["locomo"]["skipped"]["adversarial"] -= 1
    with pytest.raises(ValueError):
        verify_public(report)


def test_replay_local_preview_evidence():
    from scripts.verify_preview import verify_local

    verify_local()


def test_replay_two_local_models_on_frozen_calibration():
    from scripts.verify_preview import verify_models

    verify_models()


def test_scenario_replay_cannot_mix_weights_or_change_sampling():
    from scripts.verify_preview import verify_scenarios

    file = Path("docs/testing/v0.5/models/qwen.json")
    study = json.loads(file.read_bytes())
    wrong_model = {**study["files"], "weights_sha256": "0" * 64}
    with pytest.raises(ValueError, match="binaries"):
        verify_scenarios(study, {"files": wrong_model}, study["files"])
    with pytest.raises(ValueError, match="sampling"):
        verify_scenarios({**study, "temperature": 1}, {"files": study["files"]}, study["files"])


def test_inference_cost_requires_one_complete_untruncated_decision_per_order():
    from scripts.calibration_cost import parse_log, summarize_cost

    entry = (
        "I slot print_timing: id 0 | task 12 | prompt eval time = 100.11 ms / 240 tokens\n"
        "I slot print_timing: id 0 | task 12 |       total time = 100.12 ms / 241 tokens\n"
        "I slot release: id 0 | task 12 | stop processing: n_tokens = 240, truncated = 0\n"
    )
    calls = parse_log(entry)
    assert calls == [[12, 240, 100.12]]
    for bad in (
        entry + entry,
        entry.replace("truncated = 0", "truncated = 1"),
        entry.replace("241 tokens", "245 tokens"),
        entry.replace("total time", "no time"),
    ):
        with pytest.raises(ValueError):
            parse_log(bad)
    rows = [[i, 100 + i, 20.3] for i in range(5)]
    report = summarize_cost("EACPS", rows)
    assert report["E"]["input_tokens"] == 100
    assert report["S"]["output_tokens"] == 1
    assert report["A"]["p95_ms"] == 20.3
    with pytest.raises(ValueError):
        summarize_cost("EACPS", rows[:-1])
