import pytest

from scripts.value import allocate as a
from scripts.value.decisions import Row


def entry(k, start, end="eq", role="direct") -> Row:
    return {"id": k, "signs": {"start": start, "end": end}, "role": role, "workflow": "orders"}


def test_independent_questions_are_allocated_before_revealing_any_decision():
    rows = [entry("a", "lt"), entry("b", "gt"), entry("c", "lt"), entry("d", "gt"),
            entry("e", "lt"), entry("f", "lt", role="linked"), entry("g", "gt", role="linked")]
    selected = a.lessons(rows, 0)
    for k in a.CHOOSERS:
        assert len(set(selected[k])) == 3
    assert not {"f", "g"}.intersection(selected["joint"])
    assert a.lessons(rows[::-1], 0) == selected
    assert a.lessons(rows[:4], 0) == {}
    with pytest.raises(ValueError):
        a.lessons([{**q, "winner": "left"} for q in rows], 0)
    with pytest.raises(ValueError):
        a.lessons([*rows, rows[0]], 0)


def test_opposite_directors_or_tied_fields_do_not_prove_which_field_matters():
    rows = [entry("a", "lt", "gt"), entry("b", "gt", "lt"), entry("c", "lt", "gt")]
    assert a.possible(rows) == ({"start", "end"}, set())
    rows[-1] = entry("c", "lt", "lt")
    assert a.possible(rows) == ({"start", "end"}, {"start", "end"})
    rows[-1] = entry("c", "eq", "lt")
    assert a.possible(rows) == ({"end"}, {"end"})


def test_budget_counts_failed_cases_and_never_borrows_a_teaching_case_for_an_exam():
    rows = [entry(k, "lt" if i % 2 else "gt") for i, k in enumerate("abcde")]
    rows += [entry("f", "lt", role="linked"), entry("g", "gt", role="linked")]
    history = a.schedule(rows, 0, separate=False)
    right = {q["id"]: "left" if q["signs"]["start"] == "lt" else "right" for q in rows}
    answers = {k: {"left": {"exact": v == "left"}, "right": {"exact": v == "right"}}
               for k, v in right.items()}
    queried = []

    def judge(k):
        queried.append(k)
        return answers[k]

    spec, cost, _ = a.assign(history, "joint", 5, 0, right, judge)
    assert cost["total"] == 5 and cost["lessons"] == 3 and len(queried) == 2
    assert spec["orders"]["roles"] == ["direct"]
    assert not {r["source"] for r in spec["orders"]["evidence"]}.intersection(queried)
    answers["g"]["right"]["exact"] = False
    spec, cost, _ = a.assign(history, "joint", 7, 0, right, judge)
    assert cost["total"] == 7 and spec["orders"]["roles"] == ["direct"]
    assert a.assign(history, "joint", 4, 0, right, judge)[0] == {}
