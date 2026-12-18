from copy import deepcopy

import pytest

from scripts.value.candidates import Pool
from scripts.value.decisions import Row
from scripts.value.donors import cross, rerank, restore, revisions
from scripts.value.ranking import Entry
from scripts.value.review_queue import Offer, evaluate, queue, reviewable


def sample():
    pool = Pool(tuple(range(7)), tuple((float(i),) for i in range(7)), {"mix": list(range(7))})
    entries = [Entry(pool, frozenset((0, 6)), i) for i in range(3)]
    _, rows = evaluate(entries, "mix", queue([Offer(0, 6, 98), Offer(1, 5, 90), Offer(2, 6, 79)]))
    return entries, rows


def test_reconstruct_only_verified_candidates_and_keep_the_donor_history_unchanged():
    entries, rows = sample()
    assert restore(entries, "mix", rows) == {0: 6, 2: 6}
    for update in ({"rank": 6}, {"accepted": False}, {"choice": "a" * 64}, {"i": 1}):
        with pytest.raises(ValueError):
            restore(entries, "mix", [{**rows[0], **update}, *rows[1:]])
    masks = revisions(["one", "two", "three"], ["one", "two", "three"], {0, 2})
    assert masks["only/one"] == masks["others/three"] == {0}
    assert masks["others/two"] == masks["all"] == {0, 2}
    assert masks["only/two"] == masks["base"] == set()
    observed = reviewable(entries, "mix")
    fitted = []

    def fit(training, targets):
        fitted.append(tuple(next(iter(item.gold)) for item in training))
        return [list(range(7)) for _ in targets], {"artifact": "e" * 64}

    dest = [Entry(entries[0].pool, frozenset([4]), 4)]
    predictions = rerank(observed, {0: 6, 2: 6}, masks, dest, fit)
    assert set(fitted) == {(0, 0, 0), (6, 0, 6), (6, 0, 0), (0, 0, 6)}
    assert len(fitted) == 4 and len(predictions) == 1
    assert all(v == [5] for v in predictions[0].values())
    assert all(e.gold == {0} for e in observed.values())


def test_adding_one_role_can_harm_another_and_the_net_effect_is_not_assumed_additive():
    rows: list[Row] = [
        {"positions": {"base": [], "all": [1], "only/a": [2], "others/a": [],
                       "only/b": [], "others/b": [2]}, "needed": 1, "available": 1},
        {"positions": {"base": [1], "all": [], "only/a": [], "others/a": [1],
                       "only/b": [1], "others/b": []}, "needed": 1, "available": 1},
    ]
    report = cross(rows, ["a", "b"])
    assert report["a"]["a"]["alone"]["net"] == 1
    assert report["b"]["a"]["added"]["lost"] == 1
    assert report["b"]["b"]["alone"]["net"] == 0
    with pytest.raises(ValueError):
        cross(rows, ["a"])
    malformed = deepcopy(rows)
    malformed[1]["positions"]["all"] = [19]
    with pytest.raises(ValueError):
        cross(malformed, ["a", "b"])
