from copy import deepcopy

import pytest

from scripts.value.decisions import Row, card, evaluate, pairs


def test_never_inject_an_absent_candidate_or_answer_hint():
    text = "只有已确认时提交。没有确认时等待。"
    assert card("L", text, False) == card("K", text, False) == ""
    assert text in card("L", text, True)
    assert text.replace("。", "。\n").strip() in card("K", text, True)
    assert "未审核" in card("K", text, True)
    with pytest.raises(ValueError):
        card("other", text, True)


def toy():
    cases: list[Row] = [{
        "id": "toy", "default": "back", "target": "next",
        "actions": {"back": "back", "next": "next", "other": "other"},
        "probes": [{"gold": k} for k in ("next", "back", "back", "next")],
    }]
    from benchmark.calibration import ORDERS
    correct = {
        ("toy", i, p): row["gold"]
        for i, row in enumerate(cases[0]["probes"]) for p in ORDERS
    }
    return cases, correct


def test_pairs_score_actions_not_letters_and_count_changed_decisions():
    cases, correct = toy()
    assert pairs(cases, correct) == {
        "both": 12, "same_action": 0, "stable_pairs": 2, "unstable_tasks": 0,
    }
    after = deepcopy(correct)
    after[("toy", 0, "012")] = "back"
    assert pairs(cases, after) == {
        "both": 11, "same_action": 1, "stable_pairs": 1, "unstable_tasks": 1,
    }
    assert evaluate(cases, after)["repeated"] == 1
    assert evaluate(cases, after)["transfer"] == 11
    assert evaluate(cases, after)["stable_rules"] == 0
    after.pop(("toy", 0, "012"))
    with pytest.raises(ValueError):
        evaluate(cases, after)


def test_constant_action_does_not_pass_an_exception_pair():
    cases, correct = toy()
    result = evaluate(cases, dict.fromkeys(correct, "next"))
    assert result["exception"] == result["both"] == 0
    assert result["same_action"] == result["misapplied"] == 12
    assert result["stable_rules"] == 0
