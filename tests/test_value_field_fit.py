import pytest

from scripts.value import field_fit as ff


def test_threshold_counts_whole_ties_and_maximizes_supported_cases():
    tied = [[900, True]] * 7 + [[800, True], [800, False], [800, False]]
    assert ff.threshold(tied) == 800
    assert ff.threshold(tied + [[800, False]]) is None
    # Adding a reliable lower-scored group can restore acceptable cumulative quality.
    assert ff.threshold(tied + [[800, False]] + [[600, True]] * 10) == 600
    assert ff.threshold([]) is None
    assert ff.threshold([[500, True]] * 7) is None
    with pytest.raises(ValueError):
        ff.threshold([[900, 1]] * 10)


def test_unseen_labels_and_maximum_score_ties_cannot_create_advice():
    a = ff.sample("demo", 2, "Who wrote that?", ["Ellen Hall\nEllen Hall met Pete Fox."])
    pair = {i: int(i < 2) * 500 for i in a.pool.ids}
    assert len(pair) >= 2 and ff.best(a, pair) == (None, 500, 500)
    assert ff.best(a, dict.fromkeys(a.pool.ids, 0))[0] is None
    pair[0] = 501
    assert ff.best(a, pair) == (("ellen", "hall"), 501, 500)
    with pytest.raises(ValueError):
        ff.best(a, {1: 3})
    assert not a.pool.features[0] == a.pool.features[1]
    assert ff.best(ff.sample("demo", 2, "Who?", []), {}) == (None, -1, -1)


def test_training_uses_only_allowed_history_and_mismatches_keep_counts():
    items = [ff.sample(str(i), i % 2, "Who?", ["Joe Fox\nSam Poe"]) for i in range(3)]
    labels = {"0": ["Joe Fox"], "1": ["Sam Poe"], "2": ["Other"]}
    aligned = ff.examples(items, labels, rotate=False)
    rotated = ff.examples(items, labels, rotate=True)
    assert [len(e.gold) for e in aligned] == [1, 1, 0]
    assert [len(e.gold) for e in rotated] == [0, 1, 1]
    with pytest.raises(ValueError):
        ff.examples(items[:2], labels, rotate=False)
