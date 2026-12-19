from itertools import product
from typing import Any

import pytest
from agent_growth.comparison_review import schedule_comparisons

SCOPE = {"workflow": "warehouse", "revision": "b" * 64}


def row(k, relation, role="intake", extra="eq") -> dict[str, Any]:
    return {**SCOPE, "run_id": str(k), "signs": {"due": relation, "received": extra}, "role": role}


def pool():
    return [row(i, "lt" if i % 2 else "gt") for i in range(8)] + [
        row("a", "lt", "dispatch"), row("b", "gt", "dispatch"), row("inactive", "eq"),
    ]


def outcomes(tasks, rows, reverse=False):
    facts = {r["run_id"]: r["signs"]["due"] for r in rows}
    return [t.answer("left" if (facts[t.run_id] == "lt") != reverse else "right") for t in tasks]


def test_review_selects_three_cases_and_keeps_two_independent_examples_per_role():
    rows = pool()
    plan = schedule_comparisons(rows, limit=7)
    assert plan == schedule_comparisons(rows[::-1], limit=7)
    assert plan.reserved == 7 and len(plan.teaching) == 3 and not plan.restricted_workflows
    teaching = outcomes(plan.teaching, rows)
    questions = plan.exams(rows, teaching)
    assert len(questions) == 4 and {r.role for r in questions} == {"intake", "dispatch"}
    assert len({t.run_id for t in (*questions, *plan.teaching)}) == 7
    checks = outcomes(questions, rows)
    result, = plan.assess(rows[::-1], teaching[::-1], checks[::-1])
    assert result.roles == ("dispatch", "intake") and not result.conflicts
    assert result.proposal.support == 3 and result.proposal.operations[0].field == "due"
    assert result.proposal.preview(**SCOPE, signs={"due": "gt"}) == "right"
    assert "inactive" not in {q.run_id for q in questions}


def test_late_verified_counterexample_is_never_hidden_behind_good_exam_cases():
    rows = pool()
    plan = schedule_comparisons(rows, limit=7)
    teaching = outcomes(plan.teaching, rows)
    questions = plan.exams(rows, teaching)
    checks = outcomes(questions, rows)
    other = next(q for q in rows if q["run_id"] not in {t.run_id for t in (*questions,
                                                                          *plan.teaching)}
                 and q["run_id"] != "inactive")
    failed, = plan.assess(rows, teaching, checks, known=[
        {"run_id": other["run_id"], "winner": "neither"},
    ])
    assert not failed.roles and failed.conflicts == (other["run_id"],)
    contested = [questions[0].answer("neither"), *checks[1:]]
    blocked, = plan.assess(rows, teaching, contested)
    assert not blocked.roles and blocked.conflicts == (questions[0].run_id,)
    with pytest.raises(ValueError):
        plan.assess(rows, teaching, checks, known=[{"run_id": "not-here", "winner": "left"}])


def test_a_snapshot_cannot_be_reassigned_and_exam_answers_bind_to_the_observed_direction():
    rows = pool()
    plan = schedule_comparisons(rows, limit=7)
    teaching = outcomes(plan.teaching, rows)
    checks = outcomes(plan.exams(rows, teaching), rows)
    for changed in ({"revision": "c" * 64}, {"role": "dispatch"}, {"signs": {"due": "lt"}}):
        with pytest.raises(ValueError):
            plan.assess([{**q, **changed} for q in rows], teaching, checks)
    with pytest.raises(ValueError):
        plan.assess(rows, outcomes(plan.teaching, rows, True), checks)
    for incomplete in (checks[:-1], [*checks, checks[0]], teaching, [*checks[1:], teaching[0]]):
        with pytest.raises(ValueError):
            plan.assess(rows, teaching, incomplete)
    with pytest.raises(ValueError):
        plan.exams(rows, teaching[:-1])
    with pytest.raises(ValueError):
        plan.teaching[0].answer("guess")


def test_only_useful_complete_proposals_get_an_exam_and_no_unknown_task_is_funded():
    rows = pool()
    limited = schedule_comparisons(rows, limit=5)
    assert limited.reserved == 5
    items = limited.exams(rows, outcomes(limited.teaching, rows))
    assert [q.role for q in items] == ["intake", "intake"]
    wrong = [t.answer("neither") for t in limited.teaching]
    assert limited.exams(rows, wrong) == ()
    result, = limited.assess(rows, wrong, [])
    assert not result.roles and not result.proposal.operations
    for source in (rows[:4], [row(i, "lt") for i in range(9)],
                   [row(i, s, extra=s) for i, s in enumerate(["lt", "gt"] * 5)]):
        assert schedule_comparisons(source, limit=9).reserved == 0
    assert schedule_comparisons(rows, limit=4).teaching == ()


def test_scopes_and_enquiry_limits_fail_closed():
    rows = pool()
    for changed in ([], rows + [rows[0]], [{**rows[0], "winner": "left"}, *rows[1:]],
                    [{**rows[0], "revision": "c" * 64}, *rows[1:]], [row("a", "guess")],
                    [row("a", "lt", "Sales!")]):
        with pytest.raises(ValueError):
            schedule_comparisons(changed, limit=7)
    bad_limits: list[Any] = [-1, False, 1.1]
    for number in bad_limits:
        with pytest.raises(ValueError):
            schedule_comparisons(rows, limit=number)
    excess = [{**r, "signs": {f"f{i}": "lt"}} for i, r in enumerate(
        [row(j, "lt") for j in range(17)]
    )]
    with pytest.raises(ValueError):
        schedule_comparisons(excess, limit=7)


def test_large_history_exposes_any_limit_on_teaching_search_and_keeps_all_sources():
    rows = [{**SCOPE, "run_id": str(i), "role": "intake",
             "signs": {f"f{j}": value for j, value in enumerate(values)}}
            for i, values in enumerate(product(("lt", "gt", "eq"), repeat=4))]
    suggestion = schedule_comparisons(rows, limit=8)
    assert suggestion.restricted_workflows == ("warehouse",)
    assert suggestion.reserved <= 8
    assert suggestion.snapshot != schedule_comparisons(rows[:-1], limit=8).snapshot
