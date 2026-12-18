import pytest

from scripts.value.impact import breakdown, compare, completed


def item(i, state, *, cost=12):
    return {"id": str(i), "exact": state, "abstained": False, "input_tokens": cost,
            "output_tokens": 1, "elapsed_us": 100 * cost, "reference": 1,
            "prediction": 1, "overlap": int(state)}


def test_attribution_links_both_improvements_and_damage_to_the_same_question():
    old = [item(i, i % 2 == 1) for i in range(5)]
    new = [item(i, i % 2 == 0, cost=9) for i in range(5)]
    original = [False, True, True, False, False]
    current = [True, False, True, False, True]
    groups = breakdown(old, new, original, current)
    assert set(groups) == {"both", "gained", "lost", "neither"}
    assert groups["both"]["gained"] == 1 and groups["lost"]["lost"] == 1
    assert groups["gained"]["count"] == 2 and groups["neither"]["lost"] == 1
    report = compare(old, new, original, current)
    assert report["gained"] == 3 and report["lost"] == 2
    assert report["break_even_harm"] == 1.5 and report["double_harm"] == -1
    assert report["wall_margin_us_per_job"] == 300
    assert report["input_saved"] == 0.25
    assert report["proposed_per_correct"]["input"] == 15
    assert report["reference_per_correct"]["generation_us"] == 3000
    with pytest.raises(ValueError):
        compare(old, new[::-1], original, current)


def test_zero_answers_and_no_new_harm_do_not_create_division_by_zero():
    original = [item(0, False)]
    result = compare(original, original, [False], [False])
    assert result["break_even_harm"] is None
    assert result["proposed_per_correct"] is None
    assert result["evidence"]["gained"]["count"] == 0


def test_coverage_uses_query_specific_cutoff_and_every_required_document():
    hit = {"positions": {"fixed": [1, 3]}, "needed": 2}
    assert not completed(hit, "fixed", 2)
    assert completed(hit, "fixed", 3)
    assert not completed({**hit, "needed": 3}, "fixed", 5)
