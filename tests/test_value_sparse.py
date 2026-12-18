from dataclasses import replace

import pytest

from scripts.value.candidates import Pool
from scripts.value.ranking import Entry
from scripts.value.sparse import samples, score, simulate


def history():
    pool = Pool(tuple(range(8)), tuple((float(i),) for i in range(8)),
                {"raw": list(range(8)), "linked": list(reversed(range(8)))})
    return [Entry(pool, frozenset({5, 6}), index % 5) for index in range(60)]


def test_limited_feedback_preserves_the_pool_and_drops_missed_queries():
    data = history()
    train = samples(data, "linked")
    assert not train["raw"]
    assert len(train["displayed"]) == len(data)
    assert train["one"] == train["displayed"]
    for name, expected in [("one", 0), ("error10", 6), ("error25", 15)]:
        wrong = sum(not v.gold.intersection({5, 6}) for v in train[name])
        assert wrong == expected and all(len(v.gold) == 1 for v in train[name])
    assert train == samples(data, "linked")
    assert all(v.gold == {5, 6} for v in data)
    data[0] = replace(data[0], gold=frozenset({11}))
    assert len(samples(data, "linked")["one"]) == 59


def test_feedback_training_never_sees_the_recipient_or_calibration_folds():
    data = history()
    data = [replace(v, gold=frozenset({2, 5, 7})) for v in data]
    recorded = [{"fold": item.fold, "needed": 3, "available": 3,
                 "positions": {"raw": [3, 6, 8], "linked": [1, 3, 6]}} for item in data]
    plans = [{"fixed": "linked"}] * 5

    def fit(training, pools):
        assert len(training) == 36 and len({r.fold for r in training}) == 3
        assert len(pools) == 12 and all(not hasattr(p, "gold") for p in pools)
        return [[2, 5, 7] for _ in pools], {}

    item = simulate(data, plans, fit=fit)
    results = score(recorded, plans, item)
    assert results["one"]["all5"] == 1 and results["one"]["positive"] == 180
    assert results["error25"]["replaced"] == 45 and results["displayed"]["signal"]
    item["log"][0]["one"]["positive"] -= 1
    with pytest.raises(ValueError):
        score(recorded, plans, item)
