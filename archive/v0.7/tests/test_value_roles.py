from copy import deepcopy

import pytest

from scripts.value.candidates import Pool
from scripts.value.decisions import Row
from scripts.value.ranking import Entry
from scripts.value.roles import (
    classify,
    conclusions,
    consider,
    fit_round,
    measure,
    role_name,
)


def example():
    roles, entries, recorded = [], [], []
    for i in range(5):
        for role in ("office", "customer"):
            n = len(entries)
            pool = Pool((0, 1, 2), tuple((n, float(d)) for d in range(3)),
                        {"base": [1, 2, 0]})
            entries.append(Entry(pool, frozenset([0, 1]), i))
            roles.append(role)
            recorded.append({"fold": i, "positions": {"base": [1, 3], "team": [1, 2]},
                             "calibration_team": [1, 2], "available": 2, "needed": 2})
    return roles, entries, recorded


def test_role_contributions_distinguish_repeated_review_and_recipient_tasks():
    from scripts.value.roles import review_roles

    names, _, rows = example()
    # Tasks 0 or 2 in each fold's local history correspond to different global IDs.
    log = [{"groups": {"shown": [{"i": 0, "accepted": True}, {"i": 3, "accepted": False}]}}
           for _ in range(5)]
    positions = [{"visible": [1], "shown": [1, 2]} for _ in rows]
    result = review_roles(names, rows, {"log": log, "positions": positions})
    assert result["office"]["verified"] == result["office"]["reviews"] == 5
    assert result["office"]["distinct"] == result["office"]["useful"] == 3
    assert result["customer"]["verified"] == 0 and result["customer"]["reviews"] == 5
    for row in result.values():
        assert row["gained"] == row["n"] == 5 and row["lost"] == 0
    with pytest.raises(ValueError):
        review_roles(names[:-1], rows, {"log": log, "positions": positions})


def test_same_roster_across_separate_and_pooled_models_with_one_or_all_source_labels():
    roles, entries, _ = example()
    calls = []

    def fit(training, targets):
        calls.append(({int(r.pool.features[0][0]) for r in training},
                      {int(p.features[0][0]) for p in targets}, {len(r.gold) for r in training}))
        return [[0, 1, 2] for _ in targets], {"artifact": "a" * 64}

    for mode, labels in (("full", 2), ("visible", 1)):
        calls.clear()
        group = fit_round(entries, roles, mode, "base", 0, fit)
        assert len(calls) == 5
        assert calls[0] == (set(range(4, 10)), set(range(4)), {labels})
        for trained, evaluated, count in calls[1:]:
            assert not trained.intersection(evaluated)
            assert len(trained) == 3 and len(evaluated) == 2 and count == {labels}
            assert len({roles[i] for i in trained}) == len({roles[i] for i in evaluated}) == 1
        assert group["counts"] == {"office": 3, "customer": 3}
    with pytest.raises(ValueError):
        fit_round(entries, roles, "unknown", "base", 0, fit)


def test_calibration_minimum_recall_and_tradeoff_are_all_required():
    def item(before, after):
        return {"needed": 2, "available": 2, "positions": {"own": before, "pool": after}}
    good = item([1], [1, 2])
    bad = item([1, 2], [])
    tie = item([1], [1])
    assert not consider([good] * 14)
    assert consider([good] + [tie] * 14)
    assert not consider([good, good, good, bad, bad] + [tie] * 10)
    assert not consider([tie] * 15)
    assert not consider([])
    assert role_name("musique", "4hop2") == "4hop"
    assert role_name("2wikimultihopqa", "inference") == "inference"


def test_recount_preserves_per_role_degradation_and_checks_selection_and_history_sizes():
    roles, entries, records = example()
    visible = [{"visible": [1, 2]} for _ in entries]
    plans = [{"fixed": "base"}] * 5

    def fit(training, targets):
        return [[0, 1, 2] for _ in targets], {"artifact": "b" * 64}

    logs = [fit_round(entries, roles, "full", "base", i, fit) for i in range(5)]
    stats = measure(roles, logs, "full", records, plans, visible)
    assert stats["all"]["pool"]["all5"] == 1
    assert not stats["gates"]["pool"]
    assert sum(item["adoptions"] for item in stats["roles"].values()) == 0
    for damage in ("count", "evaluation", "calibration"):
        bad = deepcopy(logs)
        if damage == "count":
            bad[0]["counts"]["office"] += 1
        else:
            bad[0][damage][0]["pool"] = []
        with pytest.raises(ValueError):
            measure(roles, bad, "full", records, plans, visible)

    scores = {"fixed": {"all5": .75, "recall5": .9},
              "own": {"all5": .80, "recall5": .9},
              "pool": {"all5": .85, "recall5": .91},
              "scoped": {"all5": .84, "recall5": .91, "gained": 8, "lost": 4},
              "other": {"all5": .79, "recall5": .91}}
    assert all(classify(scores, [scores]).values())
    weaker = {**scores, "pool": {"all5": .77}}
    assert not classify(scores, [scores, weaker])["pool"]
    worst = dict.fromkeys(("pool", "scoped", "other"), 0)
    group = {"gates": classify(scores, [scores]), "worst": worst}
    settings: Row = {str(i): dict.fromkeys(("full", "visible"), group) for i in range(5)}
    assert all(conclusions(settings).values())
    settings["0"]["full"] = {**group, "worst": {**worst, "pool": -.03}}
    assert not conclusions(settings)["pool"]
