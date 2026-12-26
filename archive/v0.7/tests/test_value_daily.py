import pytest

from scripts.value.daily import choices, stream
from scripts.value.decisions import Row


def job(i, *, role="direct", workflow="day", flip=False) -> Row:
    return {"role": role, "workflow": workflow, "id": str(i),
            "signs": {"start": "gt" if (i % 2) ^ flip else "lt"}}


def test_day_never_sees_its_own_result_or_unreported_outcomes():
    rows = [job(i) for i in range(7)]
    answers = {q["id"]: "right" if int(q["id"]) % 2 else "left" for q in rows}
    trial = stream(rows, set(answers), answers)
    assert list(trial["work"].values()) == [None, None, "left", "right", "left", "right", "left"]
    assert list(trial["strict"].values()) == [None] * 5 + ["right", "left"]
    empty = stream(rows, set(), {})
    assert all(not any(v.values()) for v in empty.values())
    concealed = stream(rows, {"1", "2"}, {"1": "right", "2": "left"})
    assert concealed["work"]["2"] is None and concealed["work"]["3"] == "right"


def test_disagreement_stops_the_version_and_missing_does_not_make_a_success():
    past = [{**job(i), "winner": "right" if i % 2 else "left"} for i in range(6)]
    assert choices(past, job(8))["strict"] == "left"
    unknown = {**job(6), "signs": {}, "winner": "right"}
    assert choices([*past, unknown], job(8))["strict"] == "left"
    bad = {**job(6), "winner": "right"}
    for rows in ([*past, bad], [bad, *past]):
        assert choices(rows, job(8))["work"] is None
    assert choices(past, job(8, role="linked"))["strict"] is None
    assert choices(past, job(8, role="linked"))["work"] == "left"
    assert choices(past, {**job(8), "signs": {"start": "eq"}})["work"] is None


def test_no_accidental_training_between_flows_or_on_future_answers():
    tasks = [job(1), job(2), job(3, workflow="other")]
    result = stream(tasks, {"1", "2"}, {"1": "right", "2": "left"})
    assert not any(v["3"] for v in result.values())
    with pytest.raises(ValueError):
        stream(tasks, {"1"}, {})
    with pytest.raises(ValueError):
        stream([{**tasks[0], "winner": "left"}], set(), {})
    with pytest.raises(ValueError):
        stream(tasks + tasks, set(), {})


def test_no_question_bonus_or_false_improvement_from_duplicated_orders():
    from scripts.value.daily import quality

    prior = {"n": 1000, "f1": 0.45}
    good = {"gain": 60, "loss": 10, "f1": 0.45}
    weak = {**good, "gain": 59}
    assert quality(prior, [good] * 16 + [weak] * 4)["passed"]
    assert not quality(prior, [good] * 15 + [weak] * 5)["passed"]
    assert not quality(prior, [{**good, "f1": 0.4499}] * 20)["passed"]
    assert not quality(prior, [{"gain": 150, "loss": 100, "f1": 0.5}] * 20)["passed"]
    with pytest.raises(ValueError):
        quality(prior, [good])
