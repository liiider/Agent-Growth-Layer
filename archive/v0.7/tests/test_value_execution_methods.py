import pytest

from scripts.value import execution_methods as methods
from scripts.value.decisions import Row


def _past():
    return [
        ({"start": "lt", "span": "gt"}, "left"),
        ({"start": "lt", "span": "lt"}, "left"),
        ({"start": "gt", "span": "lt"}, "right"),
    ]


def test_direct_lookup_reversal_and_minimal_field_have_different_coverage():
    past = _past()
    query = {"start": "gt", "span": "gt"}
    assert methods.lookup(past, query, "exact") is None
    assert methods.lookup(past, query, "mirror") == "right"
    assert methods.lookup(past, query, "nearest") == "right"
    assert methods.lookup(past, {"start": "gt"}, "mirror") is None
    assert methods.lookup(past, {}, "nearest") is None
    assert methods.lookup(past, {"span": "gt"}, "nearest") is None
    assert methods.lookup(past, {"start": "lt"}, "field") == "left"
    assert methods.lookup(past, {"start": "eq"}, "field") is None
    assert methods.lookup(past, {"span": "gt"}, "field") is None
    with pytest.raises(ValueError):
        methods.lookup(past, query, "unknown")


def test_an_equally_perfect_second_field_requires_deferral():
    past = [({"start": s, "end": s}, w) for s, w in [
        ("lt", "left"), ("gt", "right"), ("lt", "left"),
    ]]
    assert methods.lookup(past, {"start": "lt", "end": "gt"}, "field") is None
    assert methods.lookup(past, {"start": "lt", "end": "gt"}, "nearest") is None


def test_model_is_given_only_the_authorized_facts_and_never_sees_the_held_answer():
    tests = methods.Question("k", {"span": "gt"}, _past(), "start", "min")
    example = methods.prompt(tests, "F", False)
    assert example == methods.prompt(
        methods.Question("h", {"span": "gt"}, _past(), "end", "max"), "F", False,
    )
    assert "smaller START" not in example[1]["content"]
    assert "smaller START" in methods.prompt(tests, "R", False)[1]["content"]
    assert "SPAN=left>right" in example[1]["content"].splitlines()[-1]
    assert "SPAN=left<right" in methods.prompt(tests, "F", True)[1]["content"].splitlines()[-1]
    assert len(list(methods.requests([tests]))) == 4
    with pytest.raises(ValueError):
        methods.prompt(tests, "missing", True)


def test_schedule_extracts_teaching_and_distinct_exams_but_no_grades_for_recipients():
    cases: list[Row] = [{"id": str(i), "workflow": "w", "role": "direct",
                         "signs": {"start": "lt" if i % 2 else "gt"}} for i in range(5)]
    truth = {v["id"]: "left" if v["signs"]["start"] == "lt" else "right" for v in cases}
    grades = {k: {s: {"exact": s == v} for s in ("left", "right")} for k, v in truth.items()}
    ready, paid = methods.authorize(cases, grades)
    assert paid == 5 and ready["w"]["roles"] == ["direct"]
    assert len(ready["w"]["evidence"]) == len(ready["w"]["tests"]) == 3
    targets = [{**cases[0], "id": "target"}, {**cases[1], "id": "other", "role": "linked"}]
    queries = methods.questions(cases, targets, ready)
    assert len(queries) == 1 and queries[0].key == "target"
    assert len(queries[0].history) == 3
    with pytest.raises(ValueError):
        methods.questions(cases, [cases[0]], ready)
    with pytest.raises(ValueError):
        methods.questions(cases, [{**targets[0], "winner": "left"}], ready)
