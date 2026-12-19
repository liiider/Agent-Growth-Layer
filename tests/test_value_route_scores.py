import pytest

from scripts.value import route_scores as scores
from scripts.value.positive_study import marks


def test_induction_cost_charged_once_even_when_batches_differ_in_size():
    batch = {
        "folds": [0, 1, 0, 2, 0, 3, 4, 4],
        "audit": {str(i): {"trees": {"T": {"elapsed_us": 11 + i}}} for i in range(5)},
    }
    fees = scores.overhead(batch, "T")
    assert fees == [4, 12, 4, 13, 3, 14, 8, 7] and sum(fees) == 65
    assert scores.overhead(batch, "K") == [0] * 8


def test_full_cost_includes_the_failed_lookup_and_original_invocation():
    grades = marks({"options": ["Blue", "Green"], "references": ["Green"]})
    row = {"id": "q", "bodies": [5, 10, 20, 20, 15], "heading": 30, "bytes": 100}
    default = {"id": "q", "input_tokens": 20, "elapsed_us": 32, **grades["marks"]["left"]}
    probe = {"elapsed_us": 3, "opened": [0, 1], "side": None}
    failed = scores.apply(row, "U", probe, 15, grades, default)
    assert failed["elapsed_us"] == 50 and failed["opened"] == 100 and not failed["exact"]
    ok = scores.apply(row, "U", {**probe, "side": "right"}, 15, grades, default)
    assert ok["opened"] == 45 and ok["elapsed_us"] == 18 and ok["exact"]
    assert not ok["input_tokens"] and ok["direct"]


def test_term_table_cannot_silently_invent_a_new_question_type():
    exact = {"group": ["1" * 64, "a" * 64]}
    scores.check_terms(exact, [{"workflow": "group"}])
    for bad in ({"new": ["1" * 64]}, {"group": ["b" * 64, "b" * 64]},
                {"group": []}, {"group": ["unhashed"]}):
        with pytest.raises(ValueError):
            scores.check_terms(bad, [{"workflow": "group"}])
