import pytest

from scripts.value import probes as p
from scripts.value.decisions import Row


def task(k, signs, workflow="one", role="direct") -> Row:
    return {"id": k, "workflow": workflow, "signs": signs, "role": role}


def test_weighted_probe_discriminates_unseen_pairs_and_marks_equivalent_rules():
    rows = [task(str(i), {"start": "lt", "end": "lt"}) for i in range(30)]
    rows += [task("x", {"start": "lt", "end": "gt"}), task("y", {"span": "eq"})]
    assert p.separation(rows[0])
    chosen = p.select(rows, "weighted", 0)
    assert len(chosen) == 2 and chosen[0] != "x" and chosen[1] == "x"
    assert p.select(rows[::-1], "weighted", 0) == chosen
    assert set(p.select(rows, "random", 1)) == {q["id"] for q in rows} - {"y"}
    assert p.separation(rows[-1]) == set()
    assert len(p.separation(task("v", {"start": "lt"}))) == 11
    assert not p.separation(task("z", {"start": "lt"}, "two")) & p.separation(rows[0])


def test_held_case_cannot_supply_a_review_or_change_a_tie():
    rows = [task("a", {"start": "lt", "end": "lt"})]
    pending = [task("b", {"start": "gt", "end": "gt"}, role="linked"),
               task("c", {"start": "gt", "end": "lt"}),
               task("d", {"start": "gt"}), task("e", {"start": "lt"}, "new")]
    with pytest.raises(ValueError):
        p.select([{**rows[0], "expert": "left"}], "weighted", 1)
    for issue in ([*rows, *rows], [{**rows[0], "winner": "right"}],
                  [task("a", {"other": "lt"})]):
        with pytest.raises(ValueError):
            p.select(issue, "random", 1)
    with pytest.raises(ValueError):
        p.learn(rows, ["b"], {"b": "left"}.__getitem__)
    taught = p.learn(rows, ["a"], {"a": "left"}.__getitem__)
    assert p.suggest(taught, pending) == ["right", None, None, None]
    assert p.suggest(taught, pending, by_role=True) == [None] * 4
    with pytest.raises(ValueError):
        p.suggest(taught, rows)
    with pytest.raises(ValueError):
        p.suggest(taught, [{**pending[0], "winner": "left"}])
    assert p.suggest([{**taught[0], "winner": "neither"}], pending) == [None] * 4


def test_every_selector_obeys_the_same_budget_and_excludes_noncomparable_cases():
    rows = [task(str(i), {"start": "lt" if i % 2 else "gt"}, str(i % 3)) for i in range(30)]
    rows += [task("tie", {"start": "eq"}), {"id": "empty"}]
    for mode in p.METHODS:
        ask = p.select(rows, mode, 0)
        assert len(ask) == len(set(ask)) and "tie" not in ask and "empty" not in ask
        assert len(ask) == (3 if mode in ("weighted", "uniform") else 30)
        seen = []
        labels = p.learn(rows, ask[:5], lambda k, log=seen: log.append(k) or "right")
        assert seen == ask[:5] and [q["id"] for q in labels] == seen
        if mode not in ("random",):
            assert len({q["workflow"] for q in labels[:3]}) == 3
    with pytest.raises(ValueError):
        p.select(rows, "hidden", 1)


def test_separating_predictions_is_distinct_from_separating_exact_grades():
    row = task("a", {"start": "lt", "end": "gt"})
    diff = p.separation(row)
    graded = p.separation(row, "left")
    assert graded < diff
    assert p.separation(row, "neither") == set()
    assert p.separation(row, "right") | graded == diff
    assert p.separation(row, "left") != p.separation(row, "right")
