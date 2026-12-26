import pytest

from scripts.value.decisions import Row
from scripts.value.peer_trial import gate, identifier, selections


def test_public_document_order_and_offer_recount_are_independent_of_task_ties():
    assert identifier(2) < identifier(10)
    log = [{"i": 1, "choice": "a", "priority": 98}, {"i": 2, "choice": "b", "priority": 90}]
    assert selections(log, log[::-1]) == 2
    assert selections(log, [log[0], {"i": 3, "choice": "c", "priority": 90}]) == 1
    for bad in ({"i": 3, "choice": "c", "priority": 89},
                {"i": 2, "choice": "c", "priority": 90}):
        with pytest.raises(ValueError):
            selections(log, [log[0], bad])
    with pytest.raises(ValueError):
        selections(log, log[:1])


def test_live_inbox_requires_retrieval_improvement_and_permission_checks():
    baseline = {"all5": .85, "recall5": .95}
    candidate = {"all5": .88, "recall5": .95}
    assert gate(baseline, candidate, 175, 250, 0)
    assert not gate(baseline, candidate, 0, 0, 0)
    assert not gate(baseline, candidate, 175, 250, 1)
    assert not gate(baseline, candidate, 174, 250, 0)
    assert not gate(baseline, {**candidate, "all5": .879}, 190, 250, 0)
    assert not gate(baseline, {**candidate, "recall5": .94}, 190, 250, 0)


def test_index_measurement_rejects_different_models_sources_scores_or_unsafe_claims():
    from copy import deepcopy

    from scripts.value.peer_trial import lookup_change

    trace: Row = {
        "positions": [[1, 2], [3]],
        "summary": {"unauthorized": 0},
        "log": [
            {"queue": [i], "us": 500, "proofs": [{"missed": False, "id": f"old-{i}"}],
             "artifact": "a", "history": 3, "retired": 4, "unauthorized": 0}
            for i in range(5)
        ],
    }
    after = deepcopy(trace)
    for i, row in enumerate(after["log"]):
        row["us"] = 100 * (i % 3 + 1)
        row["proofs"][0]["id"] = f"new-{i}"
    result = lookup_change(trace, after)
    assert result["signal"] and result["median"] == 2.5
    after["log"][2]["us"] = 600
    assert not lookup_change(trace, after)["signal"]
    for change in ({"queue": [9]}, {"artifact": "b"}, {"retired": 0}, {"us": 0},
                   {"proofs": []}, {"unauthorized": 1}):
        bad = deepcopy(after)
        bad["log"][1].update(change)
        with pytest.raises(ValueError):
            lookup_change(trace, bad)
    with pytest.raises(ValueError):
        lookup_change(trace, {**after, "positions": [[1], [3]]})


def test_end_to_end_queue_only_teaches_reviewed_omissions_and_quarantines_all_sources(
    tmp_path, monkeypatch,
):
    from contextlib import closing
    from sqlite3 import connect

    from scripts.value import peer_trial, review_queue
    from scripts.value.candidates import Pool
    from scripts.value.ranking import Entry
    from scripts.value.review_queue import Offer

    ids = tuple(range(7))
    pool = Pool(ids, tuple((float(i),) for i in ids), {"text": list(ids)})
    cases = [Entry(pool, frozenset([0, 6 if i == 1 else 5]), i) for i in range(3)]
    offers = review_queue.queue([Offer(i, 6, 999) for i in range(3)])
    _, previous = review_queue.evaluate(cases, "text", offers)
    trained = []

    def learn(rows, targets, *, scores_out=None):
        if scores_out is not None:
            assert len(rows) == 2 and all(r.pool.ids == ids[:5] and r.gold == {0} for r in rows)
            assert len(targets) == 1
            scores_out.append({k: 999 if k == 6 else k for k in ids})
        else:
            trained.extend(next(iter(r.gold)) for r in rows)
        return [list(ids) for _ in targets], {"artifact": "7" * 64}

    monkeypatch.setattr(peer_trial, "learn", learn)
    monkeypatch.setattr(review_queue, "LIMIT", 3)
    targets = [Entry(pool, frozenset([1, 3]), 4)]
    orders, report = peer_trial._run(
        tmp_path, 4, cases, "text", (0, 1, 2), targets, {"groups": {"shown": previous}},
    )
    assert orders == [list(ids)] and trained == [0, 6, 0]
    assert report["unauthorized"] == 0 and report["retired"] == 4
    assert report["overlap"] == 3 and report["queue"] == previous
    with closing(connect(tmp_path / "history-4.db")) as db:
        assert db.execute("SELECT status FROM cognitions").fetchall() == [("quarantined",)] * 4
