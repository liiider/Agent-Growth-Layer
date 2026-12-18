from dataclasses import replace

import pytest

from scripts.value.candidates import Pool
from scripts.value.challenge import (
    ARMS,
    matched,
    revise,
    schedule,
    split,
    switch,
    worth_sharing,
)
from scripts.value.ranking import Entry
from scripts.value.review_queue import Offer, reviewable


def samples():
    result = []
    for i in range(24):
        ids = tuple(range(7))
        pool = Pool(ids, tuple((float(i), float(k)) for k in ids), {"list": list(ids)})
        result.append(Entry(pool, frozenset([0, 5 if i % 2 else 6]), i // 8))
    return result


def test_equal_training_size_without_current_task_or_group_and_only_own_display():
    rows = samples()
    groups = [f"same-{i // 2}" for i in range(len(rows))]
    history = reviewable(rows, "list")
    partitions = split(history, groups, (0, 1, 2))
    for members in partitions:
        who, own, peers, target = members
        assert len(own) == len(peers) == len(target) == 4
        assert {history[i].fold for i in own + target} == {who}
        assert {history[i].fold for i in peers} == {0, 1, 2} - {who}
        assert {groups[i] for i in own + peers}.isdisjoint(groups[i] for i in target)
    assert sorted(i for *_, target in partitions for i in target) == list(range(24))

    def fit(training, targets, *, scores_out):
        for entry in training:
            assert len(entry.pool.ids) == 5 and entry.gold == {0}
        for task in targets:
            scores_out.append({i: 700 if i == 6 else 900 if i == 0 else 0 for i in task.ids})
        return [], {}

    cases, audit = matched(history, groups, (0, 1, 2), "list", fit=fit)
    assert set(cases) == {"personal", "peers"}
    assert len(audit) == 6 and all(row["training"] == 4 for row in audit)
    assert all(len(v) == 24 and all(o.doc == 6 for o in v) for v in cases.values())
    other = [replace(r, gold=frozenset([0])) for r in rows]
    assert matched(reviewable(other, "list"), groups, (0, 1, 2), "list", fit=fit)[0] == cases
    with pytest.raises(ValueError):
        split(history, ["shared"] * len(groups), (0, 1, 2))


def test_noise_is_nested_and_both_false_rejection_and_false_acceptance_count():
    log = [{"i": i, "choice": str(i), "accepted": i % 2 == 0} for i in range(50)]
    a, b, c = [switch(log, n, 0) for n in (5, 10, 20)]
    assert a < b < c and len(c) == 20
    assert b == switch(log[::-1], 10, 0)
    assert a != switch(log, 5, 1)
    with pytest.raises(ValueError):
        switch(log, 51, 0)
    runs = schedule({"shown": log, "personal": log, "peers": log})
    assert set(runs) == set(ARMS)
    assert runs["shown"] == {i for i in range(0, 50, 2)}
    assert runs["budget5"] == {0, 2, 4}
    assert runs["all"] == runs["all_add"] == set(range(50))
    assert runs["confirmed_add"] == runs["omit"] == runs["shown"]
    assert runs["noise10_0"] == runs["shown"] ^ b


def test_adding_removing_and_replacing_never_mutate_the_current_history():
    original = reviewable(samples(), "list")
    offers = [Offer(0, 6, 4), Offer(1, 6, 3)]
    omitted = revise(original, offers, {0}, "omit")
    added = revise(original, offers, {0}, "confirmed_add")
    replaced = revise(original, offers, {0}, "shown")
    assert omitted[0].pool.ids == tuple(range(6)) and len(omitted[0].pool.features) == 6
    assert omitted[0].gold == {0} and 6 not in omitted[0].pool.order["list"]
    assert added[0].gold == {0, 6} and replaced[0].gold == {6}
    assert added[1] == omitted[1] == original[1] == replaced[1]
    assert original[0].gold == {0} and len(original[0].pool.ids) == 7
    with pytest.raises(ValueError):
        revise(original, offers, {8}, "shown")
    with pytest.raises(ValueError):
        revise(original, offers, {0}, "regret")


def test_more_hits_are_not_sufficient_without_recipient_advantage_and_recall():
    personal = {"all5": 0.77, "recall5": 0.85, "accepted": 100}
    peer = {"all5": 0.79, "recall5": 0.85, "accepted": 113}
    assert worth_sharing(personal, peer)
    for change in ({"accepted": 112}, {"all5": 0.78}, {"recall5": 0.849}):
        assert not worth_sharing(personal, {**peer, **change})


def test_recount_rejects_modified_denominators_and_changed_recipient_orders():
    from scripts.value.challenge_study import replay
    from scripts.value.verify import Checks

    bundle = Checks()
    original, prior = bundle.read("ranking"), bundle.read("review")
    data = bundle.read("challenge")
    results = replay(data, original, prior)
    assert results == data["summary"]
    assert not results["matched"] and results["resilient"]
    assert results["arms"]["personal"]["accepted"] == 105
    assert results["arms"]["peers"]["accepted"] == 113
    assert results["arms"]["omit"]["net"] == 0
    data["rounds"][0]["models"]["omit"]["samples"] += 1
    with pytest.raises(ValueError, match="label totals"):
        replay(data, original, prior)
    data["rounds"][0]["models"]["omit"]["samples"] -= 1
    data["positions"][0]["shown"] = [11]
    with pytest.raises(ValueError, match="Changed evidence"):
        replay(data, original, prior)
