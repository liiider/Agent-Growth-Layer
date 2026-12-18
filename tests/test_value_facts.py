from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value.decisions import Row, public
from scripts.value.fact_baseline import decisions, descriptions, replay, threshold
from scripts.value.strong import evidence, fields


def test_match_descriptions_without_answer_keys_and_replay_exactly():
    cases, spec = public(), fields()
    texts = descriptions(spec)
    assert len(texts) == len(set(texts)) == 24
    stripped = deepcopy(cases)
    for c in stripped:
        c.pop("target")
        c.pop("default")
        for item in c["probes"]:
            item.pop("gold")
    vectors = {p["task"]: (1.0, 0.0) for c in cases for p in c["probes"]}
    vectors.update({t: (0.8, 0.6) for t in texts})
    guesses = decisions(stripped, spec, vectors)
    assert guesses == decisions(cases, spec, vectors)
    assert len(guesses) == 48
    for row in guesses:
        assert row["value"] == min(spec[row["id"]]["values"])
        assert row["margin"] == 0.0
    data = evidence()
    sample: Row = {
        "semantic": hash_value(data), "spec": hash_value(spec),
        "features": {hash_value(t): {"tokens": 2, "us": 1, "ppm": [1000] * 512} for t in texts},
    }
    result = replay(sample, data, spec)
    assert result["totals"]["correct"] == 24
    assert all(v is None for v in result["thresholds"].values())
    with pytest.raises(ValueError):
        replay(sample, data, {**spec, "extra": spec["gift_refund"]})
    sample["features"].pop(hash_value(texts[2]))
    with pytest.raises(ValueError):
        replay(sample, data, spec)


def test_threshold_uses_only_other_rules_and_counts_errors_in_ties():
    train = [("training", 0.1, True)] * 4 + [("training", 0.03, False)]
    assert threshold(train, "new") == pytest.approx(0.04)
    assert threshold(train + [("new", 0.15, False)], "new") == pytest.approx(0.04)
    assert threshold(train + [("else", 0.1, False)], "new") is None
    assert threshold(train[1:], "new") is None
    assert threshold(train, "training") is None
    assert threshold(train[:-1], "new") == 0.0
