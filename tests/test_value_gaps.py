import pytest

from scripts.value import gaps


def point(i, score):
    return gaps.signal("demo", i, {"T": [score, 2], "S": [1, 3]})


def test_scores_are_ordered_padded_and_do_not_accept_labels_or_probabilities():
    expected = (42, 2, 0, 0, 0, 1, 3, 0, 0, 0)
    assert point(0, 42).vector == expected
    for item in ({"T": [5, 8]}, {"T": [1001]}, {"T": [True]}, {"S": [1] * 6},
                 {"S": [-1]}, {"T": [0.5]}, {"needed": 7}, {"available": 1}):
        with pytest.raises(ValueError):
            gaps.signal("demo", 0, {"T": [], "S": [], **item})


def test_only_confirmed_historical_failures_can_influence_the_queue():
    history = [point(i, 2 if i < 15 else 500) for i in range(30)]
    current = [point(i + 30, 2 if i < 4 else 500) for i in range(23)]
    chosen, picks = gaps.select(history, set(range(15)), current)
    assert all(len(ids) == len(set(ids)) == 4 for ids in picks.values())
    assert set(picks["near"]) == {30, 31, 32, 33}
    assert picks["calibrated"] == picks[chosen]
    assert gaps.select(history[::-1], set(range(15)), current[::-1]) == (chosen, picks)
    _, opposite = gaps.select(history, set(range(15, 30)), current)
    assert not set(picks["near"]) & set(opposite["near"])
    with pytest.raises(ValueError):
        gaps.select(history, {30}, current)
    with pytest.raises(ValueError):
        gaps.select(history + current[:1], set(), current)
    with pytest.raises(ValueError):
        gaps.select(history[:14], set(), current)


def test_one_shared_review_budget_per_fold_and_performance_on_untouched_tasks():
    n = 100
    rows = [{"fold": i % 5, "available": int(i > 14), "needed": 1} for i in range(n)]
    base = {"rows": rows, "models": [{"artifact": str(i // 2)} for i in range(10)]}
    logs = [{"model": str(i), "scores": [
        {"T": [j], "S": []} for j in range(n) if rows[j]["fold"] in (i, (i + 1) % 5)
    ]} for i in range(5)]
    result = gaps.evaluate("demo", base, logs)
    assert result["count"] == 100 and result["missing"] == 15 and result["limit"] == 20
    assert result["arms"]["first"] == {"found": 15, "false": 5, "missed": 0,
                                      "precision": .75, "recall": 1.0}
    assert not result["signal"]
    changed = [{**r, "available": 1 - r["available"]} if r["fold"] == 0 else r for r in rows]
    variation = gaps.evaluate("demo", {**base, "rows": changed}, logs)
    assert result["folds"][0] == variation["folds"][0]
    logs[4]["model"] = "3"
    with pytest.raises(ValueError):
        gaps.evaluate("demo", base, logs)


def test_cross_check_uses_saved_assignment_instead_of_refilling_the_short_answer_sample():
    trial = {"folds": [{"picks": {"near": [10, 30, 99], "calibrated": [20, 30, 99]}}]}
    source = {"rows": [{"available": int(i != 10), "needed": 1} for i in range(100)]}
    links = [{"index": i, "id": str(i)} for i in (10, 20, 30)]
    rows = [{"id": str(i), "arm": "D", "exact": i == 30, "abstained": i == 20}
            for i in (10, 20, 30)]
    matched = gaps.cross(trial, source, links, rows)
    assert matched["near"] == {"reviewed": 2, "outside": 1, "exact": 1,
                               "unanswered": 0, "unmatched_answer": 1}
    assert matched["calibrated"] == {"reviewed": 2, "outside": 0, "exact": 1,
                                     "unanswered": 1, "unmatched_answer": 0}
    with pytest.raises(ValueError):
        gaps.cross(trial, source, links, rows[:-1])
    with pytest.raises(ValueError):
        gaps.cross(trial, source, links, rows[::-1])
