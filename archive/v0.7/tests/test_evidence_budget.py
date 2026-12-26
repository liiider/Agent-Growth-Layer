import random
from statistics import fmean
from typing import Any

import pytest
from agent_growth.evidence import review_budget

WORK = {"workflow": "store.refunds", "revision": "a" * 64}


def row(i, **changes) -> dict[str, Any]:
    values = {"run_id": f"sample-{i}", "required": 2, "reference_hits": 1,
              "hits": [1, 2], "scores": [900, 800, 200, 40, 5]}
    return {**WORK, **values, **changes}


def test_history_yields_a_reproducible_recommendation_with_no_current_labels():
    trials = [row(i) for i in range(10)]
    result = review_budget(trials)
    assert result == review_budget(trials[::-1])
    assert result.cutoff == 800 and result.tasks == 10 and result.gained == 10
    assert result.regressed == 0 and result.kept == 20 and result.available == 50
    assert result.reference_recall == 0.5 and result.projected_recall == 1.0
    assert result.preview(**WORK, scores=[970, 805, 800, 799]) == 3
    assert result.preview(**WORK, scores=[1, 0, 0]) == 1
    assert result.preview(**WORK, scores=[]) == 0
    # If the order is fixed externally a later high-scoring item still needs its prefix.
    assert result.preview(**WORK, scores=[200, 0, 860, 300]) == 3
    assert "sample-" not in result.model_dump_json()
    trials[1] = row(1, scores=[999, 800])
    assert review_budget(trials).history_sha256 != result.history_sha256


def test_no_valid_cutoff_means_silence_even_for_perfect_scores():
    records = [row(i, reference_hits=2) for i in range(10)]
    decision = review_budget(records)
    assert decision.cutoff is None
    assert decision.preview(**WORK, scores=[1000]) is None
    assert decision.projected_all is None and decision.kept is None
    assert review_budget(records, min_gain_bps=0).cutoff == 800
    entries = [row(0), row(1, reference_hits=2, required=3, hits=[])]
    assert review_budget(entries).cutoff is None  # Better complete rate, lower recall.
    one_gain = [row(i, reference_hits=2) for i in range(49)] + [row(50)]
    assert review_budget(one_gain).cutoff == 800
    assert review_budget([*one_gain, row(51, reference_hits=2)]).cutoff is None


def test_no_credit_for_retries_cross_workflow_or_another_version():
    result = review_budget([row(0)])
    for records in ([], [row(0), row(0)], [row(0), row(1, workflow="other")],
                    [row(0), row(1, revision="b" * 64)]):
        with pytest.raises(ValueError):
            review_budget(records)
    for proposal in ({"workflow": "other"}, {"revision": "b" * 64}, {"scores": [True]},
                     {"scores": [0.5]}, {"scores": [0] * 6}, {"scores": [1001]}):
        request: dict[str, Any] = {**WORK, "scores": [1], **proposal}
        with pytest.raises(ValueError):
            result.preview(**request)
    for minimum in (-1, True, 10001):
        with pytest.raises(ValueError):
            review_budget([row(0)], min_gain_bps=minimum)


@pytest.mark.parametrize("mutation", [
    {"run_id": ""}, {"required": 0}, {"reference_hits": 3}, {"scores": [500]},
    {"scores": [500, -1]}, {"scores": [500, 300.0]}, {"scores": [500, True]},
    {"hits": [1, 1]}, {"hits": [2, 1]}, {"hits": [1, 2, 3]}, {"hits": [0]},
    {"hits": [6]}, {"hits": [True]}, {"notes": "do not send text"},
    {"scores": {1, 4}}, {"hits": {1, 2}},
])
def test_invalid_positions_scores_and_unexpected_text_are_rejected(mutation):
    with pytest.raises(ValueError):
        review_budget([row(0, **mutation)])


def test_binary_search_agrees_with_direct_enumeration_for_unordered_scores():
    randomizer = random.Random(42)
    for _ in range(12):
        entries = [
            row(i, scores=[randomizer.randrange(1001) for _ in range(5)],
                hits=sorted(randomizer.sample(range(1, 6), 2)),
                reference_hits=randomizer.randrange(3))
            for i in range(8)
        ]
        best = None
        for threshold in range(1001):
            n = []
            for sample in entries:
                k = max((i for i, score in enumerate(sample["scores"], 1)
                         if score >= threshold), default=1)
                n.append(sum(i <= k for i in sample["hits"]))
            if (fmean(n) >= fmean(r["reference_hits"] for r in entries)
                    and n.count(2) > sum(r["reference_hits"] == 2 for r in entries)):
                best = threshold
        assert review_budget(entries).cutoff == best
