import copy

import pytest

from benchmark.retrieval import search
from scripts.value.candidates import FIXED, retrieve
from scripts.value.decisions import Row
from scripts.value.evidence import combine, crossfit, fold_map, qualification, score_rows


def test_catalog_retrieval_preserves_baseline_and_expands_a_missing_link():
    documents = [
        "Echo Station\nThe station was designed by Roberta Clarke.",
        "Roberta Clarke\nBorn in Catoosa, she worked for the navy.",
        "Weather\nA brief history of rain.",
    ]
    questions = ["Where was the designer of Echo Station born?", "", "designer station"]
    pools = retrieve("hotpotqa", documents, questions)
    assert [row.order["raw"] for row in pools] == search(documents, questions)
    assert 1 not in pools[2].order["raw"] and 1 in pools[2].ids
    assert pools[1].ids == ()
    for row in pools:
        assert set(row.order) == set(FIXED)
        assert len(set(row.ids)) == len(row.ids) == len(row.features)
        assert all(len(item) == len(pools[0].features[0]) for item in row.features)
        for ranked in row.order.values():
            assert len(ranked) <= 10 and set(ranked) <= set(row.ids)


def test_conversation_and_history_candidates_never_escape_the_passed_scope():
    conversation = ["Amy: My pet is a cat.", "Ben: What did you call it?", "Amy: Whiskers."]
    result, = retrieve("locomo", conversation, ["Who owns Whiskers?"])
    assert 2 in result.ids and 1 in result.ids
    sessions = ["user: I ran in May.\nassistant: Nice.", "user: Hi.\nassistant: In May."]
    history, = retrieve("longmemeval", sessions, ["What did I do in May?"])
    assert history.order["raw"] == search(sessions, ["What did I do in May?"])[0]
    for name in FIXED:
        assert set(history.order[name]) <= {0, 1}


def test_no_fold_leaks_calibration_or_recipient_labels_to_the_estimator():
    groups = [f"g{i}" for i in range(10)] * 2
    split = fold_map(groups)
    assert fold_map(groups[::-1]) == split
    assert len(split) == 10 and set(split.values()) == set(range(5))
    assert {sum(v == i for v in split.values()) for i in range(5)} == {2}
    for held in range(5):
        personal, team, calibration, waiting = crossfit(held)
        assert waiting == held and personal in team
        assert len(team) == 3 and set(team).isdisjoint({calibration, waiting})
        assert calibration != waiting
    with pytest.raises(ValueError):
        crossfit(5)


def test_scoring_uses_all_relevant_documents_and_separate_calibration_decisions():
    rows: list[Row] = [
        {"fold": i, "needed": 2, "available": 2, "calibration_team": [1, 4],
         "positions": {**{arm: [1, 6] for arm in FIXED}, "personal": [1, 3], "team": [1, 4]}}
        for i in range(5)
    ]
    result = combine(rows)
    assert result["arms"]["raw"]["all5"] == 0
    assert result["arms"]["raw"]["recall5"] == 0.5
    assert result["arms"]["team"]["all5"] == 1
    assert not result["strong"]
    assert result["approved_folds"] == 5
    assert result["arms"]["published"]["all5"] == 1
    changed = copy.deepcopy(rows)
    changed[0]["positions"]["team"] = [1, 9]
    altered = combine(changed)
    assert altered["selection"] == result["selection"]
    assert altered["arms"]["published"]["all5"] == 0.8
    changed[0]["calibration_team"] = [1, 9]
    altered = combine(changed)
    assert altered["selection"][0] == result["selection"][0]
    assert altered["approved_folds"] == 4
    assert altered["arms"]["published"]["all5"] == 0.6
    bad = copy.deepcopy(rows)
    bad[1]["positions"]["raw"] = [1, 1]
    with pytest.raises(ValueError):
        score_rows(bad, "raw")
    bad[1]["positions"]["raw"] = [0, 11]
    with pytest.raises(ValueError):
        score_rows(bad, "raw")
    with pytest.raises(ValueError):
        combine(rows[1:])


def test_strong_signal_requires_extra_value_from_the_team_and_no_recall_loss():
    scores = {
        "raw": {"all5": 0.50}, "fixed": {"all5": 0.53, "recall5": 0.77},
        "team": {"all5": 0.61, "recall5": 0.8}, "personal": {"all5": 0.58},
    }
    assert qualification(scores)
    for key, item in [("personal", {"all5": 0.60}), ("team", {"all5": 0.64, "recall5": 0.76}),
                      ("raw", {"all5": 0.52}), ("fixed", {"all5": 0.60, "recall5": 0.79})]:
        assert not qualification({**scores, key: item})


def test_fitting_sees_only_allowed_labels_and_uses_one_model_for_both_new_folds():
    from scripts.value.ranking import Entry, fit_folds

    tasks = retrieve("locomo", ["Tina: Tom came.", "Tom: Tina came."], ["Who came?"] * 5)
    records = [Entry(pool, frozenset({i % 2}), i) for i, pool in enumerate(tasks)]
    fits = []

    def fake(train, predict):
        fitting = {entry.fold for entry in train}
        unseen = {i for i, pool in enumerate(tasks) if any(p is pool for p in predict)}
        assert not fitting & unseen
        fits.append((fitting, unseen))
        assert all(not hasattr(p, "gold") for p in predict)
        return [list(row.ids) for row in predict], {"fixture": True}

    rows, audit = fit_folds(records, fake)
    assert len(fits) == len(audit) == 10
    for fold in range(5):
        single, combined, approval, held = crossfit(fold)
        assert ({single}, {held}) in fits
        assert (set(combined), {held, approval}) in fits
    assert all(row["positions"]["team"] == row["calibration_team"] for row in rows)

    def incorrect(train, predict):
        return [[999] for _ in predict], {}

    with pytest.raises(ValueError):
        fit_folds(records, incorrect)


def test_archive_requires_ten_consistent_model_records_per_source():
    from scripts.value.transfer_evidence import check_audit

    rows = [{"fold": i} for i in range(5)]
    logs = []
    for held in range(5):
        single, team, valid, _ = crossfit(held)
        for arm, history, targets in [("personal", [single], [held]),
                                      ("team", list(team), [held, valid])]:
            logs.append({"held": held, "arm": arm, "train_folds": history,
                         "predict_folds": targets, "predicted": len(targets),
                         "examples": len(history), "artifact": "a" * 64,
                         "training_us": 1, "prediction_us": 2, "samples": 5, "relevant": 1,
                         "candidates_scored": 10})
    check_audit(rows, logs)
    with pytest.raises(ValueError):
        check_audit(rows, logs[:-1])
    logs[4]["train_folds"] = logs[4]["predict_folds"]
    with pytest.raises(ValueError):
        check_audit(rows, logs)


def test_source_verification_is_per_question_and_locks_dialogue_groups(tmp_path, monkeypatch):
    from benchmark.datasets import Case
    from benchmark.protocol import hash_value
    from scripts.value import transfer_evidence as study

    groups = []
    records = []
    for i in range(5):
        docs = [f"One: camera {i}", "Two: weather"]
        cases = [Case(f"query-{i}-{j}", f"camera {i} model {j}", "demo", frozenset({0}))
                 for j in range(2)]
        groups.append((docs, cases))
        for c, ids in zip(cases, search(docs, [row.question for row in cases]), strict=True):
            records.append(study._original(c, ids))
    monkeypatch.setattr(study, "verify", lambda root, name: {"checked": "yes"})
    monkeypatch.setattr(study, "batches", lambda root, name: iter(groups))
    reference = {"sha256": {"checked": "yes"}, "cases_sha256": hash_value(records)}
    result = study.load_inputs(tmp_path, "locomo", reference)
    assert len(result) == 10
    assert all(a.fold == b.fold for a, b in zip(result[::2], result[1::2], strict=True))
    with pytest.raises(ValueError):
        study.load_inputs(tmp_path, "locomo", {**reference, "cases_sha256": "changed"})
