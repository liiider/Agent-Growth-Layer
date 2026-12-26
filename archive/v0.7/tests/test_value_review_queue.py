from dataclasses import replace

import pytest

from scripts.value.candidates import Pool
from scripts.value.ranking import Entry
from scripts.value.review_audit import exposure, measure, validate
from scripts.value.review_queue import (
    METHODS,
    Offer,
    build,
    evaluate,
    primary,
    queue,
    reviewable,
)


def example(worker=0):
    # Linking rewards item 6. Position six contains item 5.
    features = tuple((float(i), strength, 0.0)
                     for i, strength in enumerate((1, .9, .8, .7, .6, .2, .4)))
    order = {"fixed": list(range(7))}
    return Entry(Pool(tuple(range(7)), features, order), frozenset([0, 6]), worker)


def test_cross_worker_predictions_exclude_author_and_do_not_use_unseen_labels():
    history = [example(i) for i in range(3)]
    train = reviewable(history, "fixed")
    assert all(item.gold == {0} for item in train.values())
    seen = []

    def predict(training, targets, *, scores_out):
        seen.append([(r.fold, len(r.pool.ids)) for r in training])
        assert all(item.gold == {0} for item in training)
        assert len(targets) == 1
        scores_out.append({k: 999 if k == 0 else k for k in range(7)})
        return [], {}

    plans = build(train, "fixed", (0, 1, 2), fit=predict)
    assert set(plans) == set(METHODS)
    assert all(o.doc == 5 for o in plans["sixth"])
    assert all(o.doc == 6 for name, offers in plans.items() if name != "sixth" for o in offers)
    assert len(seen) == 6
    for length in (5, 7):
        assert {tuple(w for w, _ in run) for run in seen if run[0][1] == length} == {
            (1, 2), (0, 2), (0, 1),
        }
    changed = [replace(r, gold=frozenset((0, 5))) for r in history]
    assert plans == build(reviewable(changed, "fixed"), "fixed", (0, 1, 2), fit=predict)
    approved, log = evaluate(history, "fixed", plans["shown"])
    assert approved == {0: 6, 1: 6, 2: 6} and all(p["accepted"] for p in log)
    assert not evaluate(changed, "fixed", plans["shown"])[0]


def test_limit_unique_order_and_reject_out_of_bounds_or_already_shown():
    requests = [Offer(i, 6, i) for i in range(97)]
    batch = queue(requests)
    assert len(batch) == 50 and (batch[0].index, batch[-1].index) == (96, 47)
    assert queue(requests[::-1]) == batch
    with pytest.raises(ValueError):
        queue([requests[0], requests[0]])
    for o in (Offer(0, 1, 0), Offer(0, 8, 0), Offer(-1, 5, 0)):
        with pytest.raises(ValueError):
            evaluate([example()], "fixed", [o])
    partial = replace(example(), gold=frozenset([6]))
    assert not reviewable([partial], "fixed")


def test_primary_compares_the_best_rates_and_best_all5_even_if_different():
    raw = {"all5": 0.7, "recall5": 0.8}
    arms = {k: {**raw, "accept_rate": 0.1} for k in METHODS}
    arms["link"]["accept_rate"] = 0.3
    arms["sixth"]["all5"] = 0.72
    arms["shown"].update(accept_rate=0.5, all5=0.73)
    assert primary(arms, raw)
    for key, val in (("accept_rate", 0.49), ("all5", 0.72), ("recall5", 0.79)):
        assert not primary({**arms, "shown": {**arms["shown"], key: val}}, raw)
    assert not primary({**arms, "gap": {**raw, "accept_rate": 0.40}}, raw)


def test_one_review_means_one_question_one_unshown_document_one_judgment():
    offers = queue([Offer(0, 6, 5), Offer(1, 5, 4)])
    _, log = evaluate([example(), example()], "fixed", offers)
    rows = [{"needed": 2, "available": 2, "positions": {"fixed": [1, 7]}}] * 2
    assert validate("shown", rows, "fixed", log) == 1
    for bad in ({"rank": 1}, {"accepted": False}, {"i": -1}, {"priority": 1}):
        with pytest.raises(ValueError):
            validate("shown", rows, "fixed", [{**log[0], **bad}, log[1]])
    with pytest.raises(ValueError):
        validate("sixth", rows, "fixed", log)
    with pytest.raises(ValueError):
        validate("shown", rows, "fixed", [log[0], log[0]])


def test_recount_restores_the_exact_history_and_requires_retraction():
    rows = [{"needed": 2, "fold": i, "available": 2, "positions": {"fixed": [1, 7]}}
            for i in range(5)]
    plans = [{"fixed": "fixed"}] * 5
    old = {"positions": [{"visible": [1, 7]}] * 5, "log": [{"count": 3}] * 5}
    history = [example(i) for i in range(3)]
    positions = {"visible": [1, 7], **{k: [2, 5] for k in METHODS}}
    positions["sixth"] = [1, 7]
    logs = []
    for i in range(5):
        groups = {}
        for arm in METHODS:
            offers = [Offer(n, 5 if arm == "sixth" else 6, 0) for n in range(3)]
            _, groups[arm] = evaluate(history, "fixed", queue(offers))
        logs.append({"groups": groups, "retired": 3, "count": 3,
                     "possible": {"sixth": 3, "extra": 3},
                     "proofs": [{"blocked": True, "missed": True, "review": "yes",
                                 "fingerprint": "c" * 64, "event": f"evt-{i}-{n}"}
                                for n in range(3)]})
    trial = {"log": logs, "positions": [positions] * 5}
    result = measure(rows, plans, old, trial)
    assert result["verified"] == 15 and not result["signal"]
    report = exposure(rows, trial, "shown")
    assert report == {"distinct": 5, "useful": 5, "net": [1, 1, 1, 1, 1], "outside_trace": 0}
    assert exposure(rows, trial, "sixth")["useful"] == 0
    assert result["arms"]["sixth"]["per_hit"] is None
    assert result["arms"]["shown"]["gained"] == 5
    logs[-1]["retired"] = 2
    with pytest.raises(ValueError):
        measure(rows, plans, old, trial)
