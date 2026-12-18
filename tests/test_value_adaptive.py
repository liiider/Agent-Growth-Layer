from copy import deepcopy

import pytest

from scripts.value.adaptive import assess, decide, observations
from scripts.value.answer_sources import SAMPLE_SIZE, select
from scripts.value.decisions import Row


def example() -> tuple[Row, list[Row], list[Row]]:
    fixed, team = [600, 100, 50, 40, 10], [920, 890, 50, 30, 25]
    rows = [
        {"fold": i % 5, "needed": 2, "available": 2,
         "positions": {"team": [1, 2], "personal": [1, 3], "raw": [1, 6]},
         "calibration_team": [1, 2]}
        for i in range(15)
    ]
    models = [{"artifact": f"{i:064x}"} for i in range(10)]
    source = {"rows": rows, "models": models}
    plans = [{"fixed": "raw"} for _ in range(5)]
    data = [{"model": models[2 * i + 1]["artifact"],
             "scores": [{"S": fixed, "T": team} for _ in range(6)]} for i in range(5)]
    return source, plans, data


def test_only_validation_labels_set_the_rule_and_only_scores_reach_the_preview():
    source, plans, data = example()
    observed = observations("locomo", source, plans, data, 0)
    assert len(observed["T"]) == 3
    assert observed["T"][0]["reference_hits"] == 1
    assert set(observed["T"][0]) == {"workflow", "revision", "required", "run_id",
                                    "reference_hits", "hits", "scores"}
    first = decide("locomo", source, plans, data, 0)
    assert first["T"]["cutoff"] == 890 and first["S"]["cutoff"] == 1000
    for r in source["rows"]:
        r["positions"]["team"] = [4, 6]
        if r["fold"] != 1:
            r["calibration_team"] = []
            r["positions"]["raw"] = [1, 2]
    assert decide("locomo", source, plans, data, 0) == first
    source["rows"][1]["calibration_team"] = []
    source["rows"][6]["calibration_team"] = []
    assert decide("locomo", source, plans, data, 0)["T"]["cutoff"] is None


def test_adaptive_all_sources_no_selection_and_a_fold_that_falls_back():
    source, plans, data = example()
    summary, choices = assess("locomo", source, plans, data)
    assert len(choices) == 15
    assert choices[0] == {"team": True, "B": 5, "H": 1, "D": 2, "L": 2, "I": 2}
    assert summary["arms"]["D"]["all"] == 1 and summary["arms"]["B"]["all"] == 0
    assert summary["vs"]["B"] == {"gained": 15, "lost": 0}
    assert summary["arms"]["D"]["documents"] == 30
    for r in source["rows"]:
        if r["fold"] == 1:
            r["calibration_team"] = []
    changed, choices = assess("locomo", source, plans, data)
    assert not choices[0]["team"] and choices[0]["D"] == 5
    assert changed["arms"]["D"]["documents"] == 39
    assert changed["arms"]["D"]["all"] == 12 / 15
    bad = deepcopy(data)
    bad[3]["model"] = "8" * 64
    with pytest.raises(ValueError):
        assess("locomo", source, plans, bad)
    bad = deepcopy(data)
    bad[2]["scores"].pop()
    with pytest.raises(ValueError):
        assess("locomo", source, plans, bad)


def test_second_answer_subset_disjoint_and_ordered_without_looking_at_feedback():
    ids = [f"question-{i}" for i in range(300)]
    first = select("locomo", ids)
    second = select("locomo", ids, offset=SAMPLE_SIZE)
    assert not set(first) & set(second)
    assert len(second) == SAMPLE_SIZE and second == select("locomo", ids[::-1], offset=SAMPLE_SIZE)
    with pytest.raises(ValueError):
        select("locomo", ids[:199], offset=SAMPLE_SIZE)
