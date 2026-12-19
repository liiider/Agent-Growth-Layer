from copy import deepcopy

import pytest

from scripts.value import projection_scores as calc
from scripts.value.positive_study import marks


def test_shared_baseline_is_paid_only_when_the_projection_does_not_answer():
    grades = marks({"options": ["Aqua", "Blue"], "references": ["Blue"]})
    model = {"arm": "B", "id": "q", "input_tokens": 700, "output_tokens": 5, "elapsed_us": 9000,
             "passages": 5, "finish": "stop", "prompt_sha256": "e" * 64,
             **grades["marks"]["left"]}
    case = {"id": "q", "bytes": 500, "probes": {
        "G": {"elapsed_us": 10, "bytes": 100}, "N": {"elapsed_us": 30, "bytes": 360},
    }, "decisions": {"G": "right", "N": None}}
    picked = calc.apply(case, "G", grades, model)
    assert picked["input_tokens"] == 0 and picked["elapsed_us"] == 10
    assert picked["direct"] and picked["exact"] and picked["opened"] == 100
    fallback = calc.apply(case, "N", grades, model)
    assert not fallback["exact"] and not fallback["direct"] and fallback["opened"] == 500
    assert fallback["input_tokens"] == 700 and fallback["elapsed_us"] == 9030
    changed = deepcopy(model)
    changed["id"] = "other"
    with pytest.raises(ValueError):
        calc.apply(case, "G", grades, changed)


def test_statement_requires_direct_accuracy_and_survival_in_four_folds():
    before = {"em": 0.3, "f1": 0.5, "input_tokens": 100, "elapsed_us": 200}
    improved = {**before, "em": 0.46, "direct": 100, "direct_correct": 95}
    assert calc.threshold(before, improved, [1, 0, 0, 1, -1])
    assert not calc.threshold(before, improved, [1, -1, 0, 1, -1])
    assert not calc.threshold(before, {**improved, "direct_correct": 94}, [1] * 5)
    cheap = {**improved, "em": 0.3, "input_tokens": 50, "elapsed_us": 100}
    assert calc.threshold(before, cheap, [0] * 5)
    assert not calc.threshold(before, {**cheap, "f1": 0.4}, [1] * 5)


def test_reader_reuses_only_the_preassigned_slice_and_checks_every_prompt():
    from benchmark.protocol import hash_value
    from scripts.value import answers, projection_run
    from scripts.value.decisions import Row

    tasks: list[Row] = [
        {"id": str(i), "question": "Where?",
         "passages": {"B": ["one", "two", "three", "four", "five"]}} for i in range(3)
    ]
    prompts = {t["id"]: hash_value(answers.render(t, "B")) for t in tasks}
    plan = {"reused": ["1"], "prompts": prompts}
    truth = {key: {"references": ["Paris"], "options": []} for key in prompts}
    truth["2"]["options"] = ["Rome", "Paris"]
    calls = [
        {"id": key, "prompt_sha256": prompts[key], "arm": "B", "reply": "Paris",
         "input_tokens": 100, "output_tokens": 1, "elapsed_us": 10, "finish": "stop"}
        for key in ("0", "2")
    ]
    report = projection_run.grade(tasks, plan, calls, truth)
    assert [r["id"] for r in report["rows"]] == ["0", "2"]
    assert report["grades"]["2"]["winner"] == "right"
    with pytest.raises(ValueError):
        projection_run.grade(tasks, plan, calls[:1], truth)
    tasks[1]["question"] = "Different?"
    with pytest.raises(ValueError):
        projection_run.grade(tasks, plan, calls, truth)
