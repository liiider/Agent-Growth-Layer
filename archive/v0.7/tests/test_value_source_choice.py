from copy import deepcopy

import pytest

from scripts.value import source_choice as choice


def sample(index, fold, target):
    candidates = {"B": [0, 2, 3, 4, 5, 1], "U": [1, 2, 3, 4, 5, 0]}
    return {
        "n": 6, "fold": fold, "gold": [target],
        "user_marks": int(target != 0), "different": False, "category": "turns",
        "orders": {k: candidates["U" if k == "U" else "B"] for k in "BUSRLJPT"},
        "sizes": {str(j): 180 + index for j in range(6)},
    }


def example():
    rows = [sample(i, f, i) for f in range(5) for i in range(3)]
    questions = ["Which advice did you give?", "How many shoes did I get?", "Both"] * 5
    return rows, questions


def test_keep_only_old_jobs_where_the_choice_changed_coverage():
    rows, _ = example()
    assert [choice.target(r, "D") for r in rows[:3]] == ["B", "U", None]
    assert [choice.target(r, "W") for r in rows[:3]] == ["B", "U", "U"]
    both_bad = dict(rows[0], gold=[0, 1])
    assert choice.target(both_bad, "D") is None


def test_words_count_once_and_tied_unseen_question_defaults_to_user():
    assert choice.terms("MY my my") == ("my", "my my")
    model = choice.fit([("advice you gave", "B"), ("my shoes", "U")])
    assert model.decide("your advice") == "B"
    assert model.decide("my shoe") == model.decide("where") == "U"
    assert choice.fit([]).decide("none") == "U"
    assert choice.fit([("my own report", "B")]).decide("yours") == "B"


def test_only_prior_work_can_change_the_selector_and_marked_position_not_passed_out():
    rows, questions = example()
    protocol = choice.build(rows, questions)
    changed = deepcopy(rows)
    for r in changed:
        if r["fold"] in (0, 1):
            r.update(gold=[1], user_marks=1)
    other = choice.build(changed, questions)
    assert protocol["routes"][:3] == other["routes"][:3]
    assert "shoes" not in str(protocol)
    assert all(r["selected"] == 6 for r in protocol["fits"] if r["arm"] == "D")
    assert all(r["selected"] == 2 for r in protocol["fits"] if r["arm"] == "P1")
    report = choice.compare(rows, protocol)
    assert report["arms"]["D"]["5"]["all"] == 15
    assert report["arms"]["T"]["5"]["all"] == 10
    assert all("D" not in r["orders"] for r in rows)


def test_reject_inconsistent_counts_or_undeclared_choices_in_archive():
    rows, questions = example()
    protocol = choice.build(rows, questions)
    bad = deepcopy(protocol)
    bad["fits"][0]["selected"] -= 1
    with pytest.raises(ValueError):
        choice.compare(rows, bad)
    protocol["routes"][2]["D"] = "T"
    with pytest.raises(ValueError):
        choice.compare(rows, protocol)
