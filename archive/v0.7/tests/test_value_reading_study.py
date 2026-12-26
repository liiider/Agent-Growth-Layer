import pytest

from scripts.value import field_fit as ff
from scripts.value import reading_study as study
from scripts.value.decisions import hash_value


def task(key):
    return ff.sample(key, 0, "Who?", ["Evan May\nA book in April."])


def test_prediction_frozen_before_answer_and_no_unknown_is_invented():
    name = "example"
    raw = {"x": {"expert": None, "personal": ("evan", "may"), "team": None, "rotated": None}}
    picked = {k: {"value": hash_value(v) if v else None} for k, v in raw["x"].items()}
    outputs = {"name": name, "samples": {"x": {**picked, "expert": None}}}
    scores = study.grade(outputs, raw, {"x": ["Evan May"]})
    assert scores["lock"] == hash_value(outputs)
    assert scores["scores"]["x"]["personal"]["exact"]
    assert scores["scores"]["x"]["team"] is None
    with pytest.raises(ValueError):
        study.grade(outputs, {"x": {**raw["x"], "team": ("wrong",)}}, {"x": ["Evan May"]})
    with pytest.raises(ValueError):
        study.grade(outputs, raw, {"y": ["Evan May"]})


def test_duplicate_id_extra_answer_and_held_labels_rejected_before_training():
    items = [task("a"), task("b")]
    with pytest.raises(ValueError):
        ff.run(items, {"a": ["answer"]}, {}, 0)
    with pytest.raises(ValueError):
        ff.run(items * 2, {}, {}, 0)
    with pytest.raises(ValueError):
        ff.run(items, {}, {"b": ["answer"]}, 0)
