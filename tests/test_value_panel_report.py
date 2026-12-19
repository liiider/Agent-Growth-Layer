from scripts.value import panel_report as report


def test_new_budget_must_keep_effect_on_the_first_order_and_across_other_seeds():
    before = {"n": 600, "f1": 0.46}
    unchanged = {"gain": 61, "loss": 1, "f1": 0.46}
    assert report.gate([True] * 4 + [False], before, unchanged)
    assert not report.gate([False] + [True] * 4, before, unchanged)
    assert not report.gate([True] * 3 + [False] * 2, before, unchanged)
    assert not report.gate([True] * 5, before, {**unchanged, "gain": 60})


def test_numbers_are_for_the_actual_seed_and_controls_are_not_pooled():
    from scripts.value.verify import Checks

    c = Checks()
    summary = c.read("panel")["summary"]
    scores = report.comparison(summary, "2wikimultihopqa")
    assert scores["own"] == 5 and scores["balanced.40"] == 2
    assert scores["threshold.40"] == 2 and scores["random.40"] == 5
    assert len(summary["minimum"]) == 5
    assert sum(summary["minimum"]) == 193
    assert summary["flips"]["missed_output"] == 214
