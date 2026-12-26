import pytest

from scripts.value import answer_scoring as metrics
from scripts.value import step_scores
from scripts.value.decisions import Row, hash_value


def test_unavailable_steps_retain_full_fallback_cost_and_harm_is_paired():
    data, refs, calls = [], {}, []
    for i, (first, second) in enumerate(
        [("bad", "ok"), ("ok", "bad"), ("bad", None), ("bad", "bad")]
    ):
        query: Row = {"id": str(i), "role": "direct", "nav": "self", "goal": ["birth"],
                      "n": 2, "prompt": "1" * 64, "options": {}}
        if second:
            key = "self.min_start"
            query["options"][key] = hash_value(metrics.tokenize(second))
            refs[str(i)] = {key: metrics.evaluate(second, ["ok"])}
        data.append(query)
        calls.append({**metrics.evaluate(first, ["ok"]), "prompt_sha256": "1" * 64,
                      "id": str(i), "arm": "S", "passages": 5, "input_tokens": 100,
                      "elapsed_us": 345, "finish": "stop", "output_tokens": 1})
    choices = {"parts": ["self.min_start"] * 4, "whole": [None] * 4}
    step_scores.validate(data, calls, refs)
    report = step_scores.compare([], data, calls, refs, choices)
    parts = report["arms"]["parts"]
    assert parts["correct"] == 1 and parts["replaced"] == 3
    assert parts["gain"] == parts["loss"] == parts["still_wrong"] == 1
    assert parts["input_saved"] == 300 and parts["time_saved_us"] == 3 * 345
    assert parts["unreadable"] == 1 and parts["unlearned"] == 0
    assert report["vs"]["whole"]["loss"] == 1
    nested = {"terminal": choices["parts"], "path": choices["whole"]}
    second = step_scores.compare([], data, calls, refs, nested, focus="terminal")
    assert second["arms"]["terminal"] == parts
    assert second["vs"]["path"] == report["vs"]["whole"]
    refs["0"]["self.min_start"]["reference_sha256"] = "2" * 64
    with pytest.raises(ValueError):
        step_scores.validate(data, calls, refs)
