import pytest

from scripts.value import work_results as work
from scripts.value import work_study as study


def task(i, sign, role="direct"):
    return {"id": str(i), "workflow": "cost", "role": role, "signs": {"start": sign}}


def jobs():
    return [task(i, sign) for i, sign in enumerate(["lt", "lt", "gt", "gt", "lt", "lt", "gt"])]


def schedule():
    return work.prepare(jobs(), ("0", "1", "2"), ("direct",))


def mark(ids):
    source = {r["id"]: r["signs"]["start"] for r in jobs()}
    return {k: "left" if source[k] == "lt" else "right" for k in ids}


def test_existing_work_can_teach_and_check_without_reusing_a_job():
    known = {"0", "2", "4", "5", "6"}
    rec = work.review(schedule(), "work", known, mark(known))
    assert not rec.paid and rec.roles == ("direct",)
    assert len(rec.lessons) == 3 and len(rec.checks) == 2
    assert set(rec.lessons).isdisjoint(rec.checks)
    assert set(rec.lessons + rec.checks) == known
    for mode in ("cached", "gaps"):
        result = work.review(schedule(), mode, known, mark(map(str, range(7))))
        assert result.lessons == ("0", "1", "2")
        assert "1" in result.paid


def test_unchosen_disagreement_is_not_filtered_by_success_or_missing_fields():
    rows = jobs() + [{"id": "missing", "role": "direct", "workflow": "cost", "signs": {}}]
    plan = work.prepare(rows, ("0", "1", "2"), ("direct",))
    all_ids = {q["id"] for q in rows}
    values = {**mark(map(str, range(7))), "missing": "neither"}
    trial = work.review(plan, "work", all_ids, values)
    assert trial.roles == ("direct",)
    unasked = next(k for k in values if k not in (*trial.lessons, *trial.checks, "missing"))
    conflict = work.review(plan, "work", all_ids, {**values, unasked: "neither"})
    assert not conflict.roles and conflict.conflicts == (unasked,)
    assert trial.lessons == conflict.lessons and trial.checks == conflict.checks


def test_another_role_cannot_supply_the_only_observations_for_a_recipient():
    pool = jobs() + [task(7, "gt", "linked")]
    plan = work.prepare(pool, ("0", "1", "2"), ("direct", "linked"))
    values = {**mark(map(str, range(7))), "7": "right"}
    found = work.review(plan, "work", set(values), values)
    assert found.roles == ("direct",)
    assert "7" not in found.checks


def test_unknown_answers_and_repeated_or_labelled_inputs_are_rejected():
    with pytest.raises(ValueError):
        work.prepare(jobs() + jobs()[:1], ("0", "1", "2"), ("direct",))
    with pytest.raises(ValueError):
        work.prepare([{**q, "winner": "left"} for q in jobs()], ("0", "1", "2"), ("direct",))
    with pytest.raises(ValueError):
        work.review(schedule(), "guess", set(), {})
    with pytest.raises(ValueError):
        work.review(schedule(), "cached", {"1"}, {})


def test_lookup_keeps_conflicting_outcomes_and_requires_support():
    target = {"span": "gt"}
    rows = [({"span": "lt"}, "left"), (target, "right")]
    for method in ("exact", "mirror", "nearest"):
        assert study.lookup(rows, target, method) == "right"
        assert study.lookup([*rows, (target, "neither")], target, method) is None
        assert study.lookup(rows, {}, method) is None
    assert study.lookup(rows[:1], target, "exact") is None
    assert study.lookup(rows[:1], target, "mirror") == "right"
