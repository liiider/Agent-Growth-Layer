import pytest

from benchmark.protocol import hash_value
from scripts.value import reading_diagnostics as rd
from scripts.value import reading_scores as rs


def test_selection_cannot_bypass_the_predeclared_calibration_and_expert_is_kept():
    sample = {"expert": "manual", "team": {"value": "model", "top": 500, "next": 499}}
    assert rs.selected(sample, {"team": None}, "manual_team") == "expert"
    assert rs.selected(sample, {"team": None}, "team") is None
    assert rs.selected(sample, {"team": None}, "top") == "team"
    sample = {**sample, "expert": None}
    assert rs.selected(sample, {"team": 501}, "manual_team") is None
    assert rs.selected(sample, {"team": 500}, "manual_team") == "team"
    with pytest.raises(ValueError):
        rs.selected(sample, {}, "rogue")


def test_gate_combines_quality_coverage_and_paired_harm():
    initial = {"correct": 28, "f1": 0.42, "n": 100}
    end = {"correct": 33, "f1": 0.44, "gain": 7, "loss": 2, "chosen": 15, "right": 12,
           "saved": 0.12, "time": 0.15}
    assert rs.signal(initial, end)
    assert not rs.signal(initial, {**end, "right": 11})
    assert not rs.signal(initial, {**end, "gain": 11, "loss": 6})
    assert not rs.signal(initial, {**end, "f1": 0.40})
    assert rs.signal(initial, {**end, "saved": 0.26, "time": 0.20, "correct": 28})


def test_bad_ties_and_banned_thresholds_fail_before_reporting():
    for bad in ((800, 800, True), (800, 801, None), (0, -1, None), (-1, 2, False)):
        with pytest.raises(ValueError):
            rs.valid(*bad)
    rs.valid(700, 680, False)
    rs.valid(900, 900, None)
    rs.valid(-1, -1, None)


def test_candidate_ceiling_keeps_failures_and_blocks_inconsistent_availability():
    sample = {"samples": {"a": {"n": 1}, "b": {"n": 0}}}
    marks = {"scores": {"a": {"team": {"exact": True}}, "b": {"team": None}}}
    flags = {"a": [True, True, True, False, False], "b": [True, False, False, True, False]}
    audit = {"lock": hash_value(sample), "rows": flags}
    assert rd.summary(audit, sample, marks) == {
        "n": 2, "present": 2, "found": 1, "good": 1, "known": 1, "unseen_correct": 1, "full": 0,
    }
    for changed in ({"a": flags["a"]}, {**flags, "a": [True, False, True, False, False]},
                    {**flags, "b": [True, False, 0, True, False]}):
        with pytest.raises(ValueError):
            rd.summary({**audit, "rows": changed}, sample, marks)


def test_reviewed_reader_replays_only_the_permitted_folds_and_full_denominator():
    from scripts.value.verify import Checks

    archive = Checks()
    name = "2wikimultihopqa"
    record, marks = (archive.read(name + "-" + part) for part in ("reading", "marks"))
    ranking = archive.read("ranking")["studies"][name]
    folds = rs.validate(record, marks, ranking)
    selected, stats = rs._direct(record, marks["scores"], folds)
    assert len(folds) == 1000 and len(selected["team"]) == 11
    assert stats["team"]["folds"] == [[0, 0], [11, 9], [0, 0], [0, 0], [0, 0]]
    assert stats["expert"]["chosen"] == stats["expert"]["right"] == 157
    changed = dict(record["audit"]["1"]["team"], floor=0)
    plans = {**record["audit"]["1"], "team": changed}
    modified = {**record, "audit": {**record["audit"], "1": plans}}
    with pytest.raises(ValueError, match="Threshold"):
        rs.validate(modified, {**marks, "lock": hash_value(modified)}, ranking)
