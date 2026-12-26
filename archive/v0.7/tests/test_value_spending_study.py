from scripts.value import spending_study as study


def test_joint_uses_both_actual_cost_and_outcome_in_the_paired_gate():
    base = {"correct": 100, "wrong": 0, "paid": [55]*5}
    more = {**base, "correct": 110}
    assert study.improved(more, base, paid=True)
    assert not study.improved({**more, "paid": [56]*5}, base, paid=True)
    assert study.improved({**more, "paid": [56]*5}, base, paid=False)
    assert not study.improved({**more, "wrong": 1}, base, paid=True)
    assert not study.improved({**more, "correct": 109}, base, paid=True)


def test_the_frozen_schedule_records_every_upper_limit_before_reading_answers():
    rows = [{"id": str(i), "role": "direct" if i < 5 else "linked",
             "workflow": "w", "signs": {"start": "lt" if i % 2 else "gt"}}
            for i in range(7)]
    all_arms = study.assignments(rows)
    assert set(all_arms) == set(study.BUDGETS)
    for controls in all_arms.values():
        assert controls["joint"][2][0] == 7
        assert controls["own"][2][0] == 5
        assert controls["matched"][2][0] == controls["isolated"][2][0] == 5
