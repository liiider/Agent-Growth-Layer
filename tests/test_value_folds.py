import pytest

from scripts.value.folds import analyze, compare, fixed


def answer(item, right):
    return {"id": item, "exact": right, "input_tokens": 10, "elapsed_us": 22,
            "prediction": 1, "reference": 1, "overlap": int(right)}


def test_drop_one_fold_reweights_by_remaining_question_count_and_keeps_regressions():
    old = [answer(i, i == 2) for i in range(7)]
    new = [answer(i, i < 2) for i in range(7)]
    result = compare(old, new, [0, 0, 1, 2, 2, 2, 2])
    assert [r["count"] for r in result["folds"]] == [2, 1, 4, 0, 0]
    assert result["wins"] == result["ties"] == result["losses"] == 1
    assert result["missing"] == 2
    assert result["drop_one_delta"] == pytest.approx([-1 / 5, 1 / 3])
    assert result["folds"][1]["lost"] == 1
    assert result["folds"][2]["delta_f1"] == 0
    with pytest.raises(ValueError):
        compare(old, new[::-1], [0, 0, 1, 2, 2, 2, 2])
    with pytest.raises(ValueError):
        compare(old, new, [0] * 6 + [6])
    with pytest.raises(ValueError):
        compare(old, new, [0, 1])
    with pytest.raises(ValueError):
        compare(old[:2] * 2, new[:2] * 2, [0, 1, 2, 3])


def test_multiple_comparisons_retain_all_cases_and_refuse_shifted_links():
    def trial(arms):
        return {"rows": [{**answer(i, a in "DMT"), "arm": a}
                         for i in range(5) for a in arms]}
    source = {"rows": [{"fold": i} for i in range(5)]}
    links = [{"id": i, "index": i} for i in range(5)]
    all_samples = [
        (trial("ARSPT"), links, "five", "T", "SP"),
        (trial("BLIHD"), links, "adaptive", "D", "BHI"),
        (trial("SVM"), links, "effect", "M", "VS"),
    ]
    for item, subset, kind, choice, reference in all_samples:
        result = analyze(source, subset, item, choice, reference)
        assert set(result) == set(reference) and all(r["wins"] == 5 for r in result.values()), kind
        with pytest.raises(ValueError):
            analyze(source, subset[::-1], item, choice, reference)


def test_unchanged_folds_include_every_record_without_fabricating_extra_model_calls():
    original = {"rows": [{**answer(i, i > 1), "arm": "S"} for i in range(5)]}
    inputs = {"rows": [{"fold": i} for i in range(5)]}
    links = [{"id": i, "index": i} for i in range(5)]
    policy = {"folds": list(range(5)), "plans": [{"candidate": None, "baseline": 5}] * 5}
    result = fixed(inputs, links, policy, original, {"rows": []})
    assert result["ties"] == 5 and result["drop_one_delta"] == [0, 0]
    assert all(r["saved_tokens"] == r["saved_us"] == 0 for r in result["folds"])
    with pytest.raises(ValueError):
        fixed(inputs, links, {**policy, "folds": [0] * 5}, original, {"rows": []})
