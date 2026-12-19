import pytest

from scripts.value import onboarding as ob
from scripts.value.decisions import Row


def example(k, sign, role="direct") -> Row:
    return {"id": k, "workflow": "orders", "signs": {"start": sign}, "role": role}


def test_school_can_complete_a_missing_direction_without_recycling_a_lesson():
    exam = [example("a", "lt"), example("b", "lt", "linked")]
    spare = [example("c", "gt"), example("d", "lt"), example("e", "gt", "linked")]
    assert ob.pick(exam, spare, "start", "all", 0) == exam
    assert ob.pick(exam, spare, "start", "pair", 0) == []
    selected = ob.pick(exam, spare, "start", "fill", 0)
    assert {r["id"] for r in selected} == {"a", "b", "c", "e"}
    with pytest.raises(ValueError):
        ob.pick(exam, [*exam, *spare], "start", "fill", 0)


def test_exam_failure_is_paid_and_cannot_be_replaced_with_a_friendlier_case():
    a, b, c = example("a", "lt"), example("b", "gt"), example("c", "lt")
    pool = [a, b, c, example("d", "gt", "linked")]
    exam = [example("e", "gt"), example("f", "lt"), example("g", "lt", "linked")]
    truth = {"a": "left", "b": "right", "c": "left"}
    checks = []

    def ask(k):
        checks.append(k)
        return {"left": {"exact": k in ("f", "g")}, "right": {"exact": k == "d"}}

    rules, account = ob.train(pool, list("abc"), exam, truth, ask, "fill", 0)
    assert set(checks) == set("defg")
    assert account["checks"] == 4 and account["extra"] == 1 and account["lessons"] == 3
    assert rules["orders"]["roles"] == ["linked"]
    assert ob.choice(rules, example("i", "lt", "linked")) == "left"
    assert ob.choice(rules, example("j", "lt")) is None
    assert ob.choice(rules, example("k", "eq", "linked")) is None
    assert ob.choice(rules, {"id": "unknown"}) is None
    with pytest.raises(ValueError):
        ob.train(pool, list("abc"), [a], truth, ask, "fill", 0)


def test_learning_does_not_confer_permission_to_teach_an_ambiguous_field():
    pool = [example(k, sign) for k, sign in zip("abc", ("lt", "gt", "lt"), strict=True)]
    for r in pool:
        r["signs"]["end"] = r["signs"]["start"]
    answers = dict(a="left", b="right", c="left")
    rules, costs = ob.train(pool, list("abc"), [example("d", "lt")],
                            answers, {}.__getitem__, "fill", 0)
    assert not rules and not costs["checks"] and costs["lessons"] == 3
