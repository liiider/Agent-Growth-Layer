from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import procedures as study


def choices():
    key = hash_value("order")
    rows = []
    for i, (s, outcome) in enumerate((("lt", "right"), ("gt", "left"), ("lt", "right"))):
        rows.append({"workflow": key, "worker": f"w{i + 1}", "id": f"trial-{i}",
                     "signs": {"end": s}, "role": "linked" if i else "direct",
                     "winner": outcome, "overlap": i == 1})
    probe = {"id": "trial-3", "signs": {"end": "lt"}, "workflow": key,
             "role": "linked", "expert": "left"}
    return rows, [probe, {"id": "unparsed"}]


def test_pooling_origin_removal_history_shuffling_and_handwritten_control():
    history, probes = choices()
    previous = deepcopy(history)
    result, plans, timing = study.predict(history, {"main": probes})
    assert history == previous and timing["fit_us"] and timing["apply_us"]["main"]
    assert next(iter(plans.values()))["support"] == 3
    assert result["main"]["team"] == result["main"]["loose"] == ["right", None]
    assert result["main"]["expert"] == ["left", None]
    for arm in ("own", "other", "w1", "w2", "w3", "w4", "separate", "rotated"):
        assert result["main"][arm] == [None, None]
    probes[0]["expert"] = "right"
    assert study.predict(history, {"main": probes})[0]["main"]["team"] == ["right", None]


def test_a_recipient_cannot_send_an_answer_and_feedback_uses_distinct_runs():
    history, probes = choices()
    with pytest.raises(ValueError, match="recipient"):
        study.predict(history, {"main": history})
    with pytest.raises(ValueError, match="twice"):
        study.predict([*history, history[0]], {"main": probes})


def test_new_counterexample_blocks_proposal_but_not_the_loose_control():
    history, probes = choices()
    history.append({**history[2], "id": "counter", "winner": "neither"})
    summary = study.predict(history, {"repeat": probes})[0]["repeat"]
    assert summary["team"] == [None, None] and summary["loose"] == ["right", None]
    assert "separate" not in summary
