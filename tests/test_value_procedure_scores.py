from copy import deepcopy
from typing import Any

import pytest

from benchmark.protocol import hash_value
from scripts.value import procedure_scores as study
from scripts.value.answer_scoring import evaluate


def join(rows):
    samples = []
    answers = []
    official = {}
    for i, ((guess, correct), role) in enumerate(zip(
        rows, ["direct", "linked", "direct", "linked", None], strict=True,
    )):
        key, prompt = hash_value(i), hash_value(f"prompt {i}")
        row: dict[str, Any] = {"id": key, "prompt": prompt}
        if role:
            candidates = {"left": "Ann", "right": "Bee"}
            grades = {s: evaluate(title, [correct]) for s, title in candidates.items()}
            row.update(role=role, options={k: v["prediction_sha256"] for k, v in grades.items()})
            official[key] = grades
        diagnostic = evaluate(guess, [correct])
        answers.append({"id": key, "prompt_sha256": prompt, "arm": "S",
                        "input_tokens": 100 + i, "elapsed_us": i + 1, "passages": 2,
                        "output_tokens": 3, "finish": "stop", **diagnostic})
        samples.append(row)
    return samples, answers, official


def example():
    return join([("Bee", "Ann"), ("Bee", "Bee"), ("unknown", "Sue"),
                 ("Ann", "Ann"), ("E", "E")])


def test_reproduction_preserves_frozen_choices_and_reports_new_times_separately():
    base = {"choices": hash_value("list"), "plans": {"x": 1}, "timing": {"fit_us": 2}}
    current = {**base, "timing": {"fit_us": 9}}
    study.same_inputs(base, current)
    assert base["timing"] != current["timing"]
    for mutation in ({"plans": {}}, {"choices": hash_value("bad")}, {"unlisted": True}):
        with pytest.raises(ValueError):
            study.same_inputs(base, {**current, **mutation})


def test_count_original_misses_correct_unchanged_and_new_damage_at_full_cost():
    rows, answers, grades = example()
    result = study.measure(rows, answers, grades, ["left", "left", "right", "left", None])
    assert result["n"] == 5 and result["correct"] == 3
    assert result["replaced"] == 4 and result["selected_correct"] == 2
    assert result["gain"] == result["loss"] == 1 and result["still_wrong"] == 1
    assert result["role_net"] == {"direct": 1, "linked": -1}
    assert result["input_saved"] == 406 and result["output_saved"] == 12
    assert result["time_saved_us"] == 10 and result["double_harm"] == -1
    assert not result["signal"]
    before = deepcopy(answers)
    improved = study.measure(rows, answers, grades, ["left", None, None, None, None])
    assert improved["correct"] == 4 and improved["signal"] and before == answers
    assert improved["f1"] == 0.8


def test_lock_changes_wrong_reference_or_wrong_order_are_not_scoreable():
    for target in ("prompt", "reference", "hash", "id", "sample", "grade", "choice"):
        rows, answers, grades = example()
        row, = rows[:1]
        picks = ["left", None, None, None, None]
        if target == "prompt":
            row["prompt"] = hash_value("wrong prompt")
        if target == "reference":
            grades[row["id"]]["right"] = evaluate("Bee", ["Joe"])
        if target == "hash":
            row["options"]["left"] = hash_value("wrong title")
        if target == "id":
            answers.reverse()
        if target == "sample":
            answers.pop()
        if target == "grade":
            grades[row["id"]]["right"]["overlap"] = 50
        if target == "choice":
            picks[-1] = "right"
        with pytest.raises(ValueError):
            study.measure(rows, answers, grades, picks)


def test_no_single_worker_cover_and_two_interventions_use_the_original_denominator():
    _, rows, grades = example()
    empty: list[str | None] = [None] * 5
    picks = {key: empty for key in (*study.WORKERS, "own")}
    picks["w1"] = ["left", None, None, None, None]
    picks["team"] = ["left", "left", "left", "left", None]
    old, new = study.outcomes(rows, grades, picks), study.outcomes(rows, grades, picks)
    report = study.interaction(old, new)
    assert report["first"]["unique"] == {"n": 3, "before": 2, "after": 1}
    assert report["first"]["vs_team"]["own"] == {"gain": 1, "loss": 1}
    assert report["joint"]["team"] == {"gain": 1, "loss": 1}
    assert report["rerank"]["team"] == {"gain": 0, "loss": 0}
    new["ids"].reverse()
    with pytest.raises(ValueError):
        study.interaction(old, new)
