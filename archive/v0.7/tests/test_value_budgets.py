from copy import deepcopy

import pytest

from scripts.value.budgets import assess, plan


def sample():
    rows = []
    for fold in range(5):
        for _ in range(3):
            rows.append({"fold": fold, "needed": 2, "available": 2,
                         "positions": {"raw": [1, 6], "team": [1, 2]},
                         "calibration_team": [1, 2]})
    return rows


def test_plans_use_the_same_models_calibration_not_the_next_models_test_results():
    rows = sample()
    # The original baseline needs just one document to get its single hit.
    decision = plan(rows, 0, "raw")
    assert decision["baseline"] == 1 and decision["candidate"] == 2
    altered = deepcopy(rows)
    for row in altered:
        row["positions"]["team"] = []
        if row["fold"] != 1:
            row["positions"]["raw"] = []
            row["calibration_team"] = []
    assert plan(altered, 0, "raw") == decision
    altered[3]["calibration_team"] = []
    altered[4]["calibration_team"] = []
    assert plan(altered, 0, "raw")["candidate"] is None


def test_baseline_can_compress_and_the_candidate_must_clear_both_requirements():
    rows = sample()
    for row in rows:
        row["positions"]["raw"] = [3, 4]
    item = plan(rows, 3, "raw")
    assert item["baseline"] == 4 and item["candidate"] is None
    for row in rows:
        row["positions"]["raw"] = [3, 6]
    for row in rows[12:]:
        row["calibration_team"] = [2, 4]
    assert plan(rows, 3, "raw")["candidate"] == 4
    rows[12]["calibration_team"] = [1, 1]
    with pytest.raises(ValueError):
        plan(rows, 3, "raw")


def test_every_receiving_job_counts_including_regressions_and_unapproved_folds():
    rows = sample()
    rows[0]["positions"]["raw"] = [1, 2]
    rows[0]["positions"]["team"] = [1]
    for row in rows[3:6]:
        row["positions"]["raw"] = [1, 5]
    decision = assess(rows, [{"fixed": "raw"} for _ in range(5)])
    assert decision["proposed"] == 4
    assert decision["total"] == len(rows)
    assert decision["plans"][0]["candidate"] is None
    assert decision["arms"]["D"]["documents"] == 3 * 5 + 12 * 2
    assert decision["vs"]["B"]["lost"] == 0
    # Give fold 2's fixed control a two-document budget via its calibration on fold 3.
    rows[9]["positions"]["raw"] = [1, 2]
    rows[6]["positions"]["raw"] = [1, 2]
    rows[6]["positions"]["team"] = [1]
    changed = assess(rows, [{"fixed": "raw"} for _ in range(5)])
    assert changed["vs"]["B"]["lost"] == 1
    assert changed["arms"]["D"]["all"] < decision["arms"]["D"]["all"]
