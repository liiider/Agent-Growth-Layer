import csv
from pathlib import Path

import pytest

from benchmark.blind import assess, items, packets, parse, review_round, reviewed_cases
from benchmark.calibration import bank


def test_first_round_reproduces_blind_disagreements():
    result = review_round("v2")
    assert result["count"] == 48
    assert result["same_verdict"] == 47
    assert result["same_unique_action"] == result["both_match_key"] == 46
    assert result["unflagged"] == 40
    assert len(result["recheck"]) == 8
    assert result["recheck"]["6f6ddf9b0a"] == ["信息不足"] * 3
    assert result["recheck"]["d9bc988de3"].count("多解") == 2
    assert result["requires_edit"] == sorted([
        "6f6ddf9b0a", "d9bc988de3", "0f919f6b6a", "4d073c421d",
    ])


def test_panel_matches_by_action_and_key_not_row_or_column(tmp_path: Path):
    ref = items(bank())
    paths = packets(ref, tmp_path)
    panels = []
    for path in paths:
        answers = []
        with path.open(encoding="utf-8-sig") as stream:
            rows = list(csv.reader(stream))[1:]
        for key, rule, text, *options in reversed(rows):
            assert rule == ref[key]["rule"] and text == ref[key]["task"]
            assert len(options) == 5 and options[3:] == ["", ""]
            letter = "ABC"[options.index(ref[key]["answer"])]
            answers.append(f"{key}|{letter}|OK|唯一匹配的业务动作")
        panels.append(parse(path, answers, ref))
        for bad in (answers[:-1], answers * 2, [answers[0].replace("|OK|", "|BAD|"), *answers[1:]]):
            with pytest.raises(ValueError):
                parse(path, bad, ref)
        changed = tmp_path / ("invalid-" + path.name)
        changed.write_text(path.read_text(encoding="utf-8-sig").replace(
            rows[0][2], "changed task"
        ), encoding="utf8")
        with pytest.raises(ValueError):
            parse(changed, answers, ref)
    assert all(panels[0][k]["letter"] != panels[1][k]["letter"] for k in ref)
    assert assess(ref, panels[:2])["unflagged"] == 48
    with pytest.raises(ValueError):
        assess(ref, [panels[0], panels[0]])
    with pytest.raises(FileExistsError):
        packets(ref, tmp_path)


def test_unresolved_or_duplicate_items_block_clearance():
    cases = bank()
    with pytest.raises(ValueError):
        items(cases + cases[:1])
    ref = items(cases)
    key = next(iter(ref))
    panels = [{k: {"letter": letter, "choice": v["answer"], "flag": False}
               for k, v in ref.items()} for letter in "AB"]
    panels[0][key]["flag"] = True
    with pytest.raises(ValueError):
        assess(ref, panels)


def test_revised_material_has_full_review_coverage_and_unchanged_gold_keys():
    rc = review_round("v2.1")
    assert rc["both_match_key"] == 48
    assert rc["unflagged"] == 45
    assert set(rc["requires_edit"]) == {"9ea7af6ae1", "985ee904ec"}
    final = review_round("v2.1.1")
    assert final["both_match_key"] == final["unflagged"] == 6
    assert not final["requires_edit"]
    old, new = bank(), reviewed_cases()
    assert len(new) == 12
    for a, b in zip(old, new, strict=True):
        for key in ("id", "domain", "default", "target", "initial"):
            assert a[key] == b[key]
        assert [p["gold"] for p in a["probes"]] == [p["gold"] for p in b["probes"]]
