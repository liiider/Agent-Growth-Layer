from dataclasses import replace

import pytest

from benchmark.protocol import hash_value
from scripts.value import split_study
from scripts.value.candidates import FIXED, Pool
from scripts.value.decisions import Row
from scripts.value.evidence import FOLDS, crossfit
from scripts.value.ranking import Entry


def source(n=20) -> list[Row]:
    return [{"needed": 2, "available": 2, "fold": i % FOLDS,
             "positions": {k: [1, 6] for k in FIXED}} for i in range(n)]


def links(n=20):
    return [[i, 2 * i, 2 * i + 1] for i in range(n)]


def test_shared_questions_and_chains_of_titles_stay_together_and_question_only_is_distinct():
    graph = links()
    graph[1][0] = graph[0][0]
    graph[2][1] = graph[1][2]
    graph[3][1] = graph[2][2]
    trials = []
    for seed in range(5):
        for method in ("questions", "titles"):
            records, plans, sizes = split_study.partition(source(), graph, method, seed)
            assert len(plans) == FOLDS and all(p["fixed"] == "raw" for p in plans)
            assert records[0]["fold"] == records[1]["fold"]
            assert sum(sizes["counts"]) == len(records)
            if method == "titles":
                assert sizes["overlap"] == 0 and sizes["largest"] == 4
                assert len({r["fold"] for r in records[:4]}) == 1
            else:
                assert sizes["largest"] == 2
                trials.append(sizes["overlap"])
    assert any(trials)
    assert source()[1]["fold"] == 1


def test_calibration_cannot_see_the_held_labels_or_reuse_original_coverage():
    data = source()
    records, _, _ = split_study.partition(data, links(), "titles", 2)
    _, _, valid, held = crossfit(1)
    for row, old in zip(records, data, strict=True):
        if row["fold"] == valid:
            old["positions"]["linked"] = [1, 2]
        if row["fold"] == held:
            old["positions"]["fusion"] = [1, 2]
    rows, plans, _ = split_study.partition(data, links(), "titles", 2)
    assert plans[held]["fixed"] == "linked"
    assert plans[0]["fixed"] == "fusion"
    assert [r["fold"] for r in rows] == [r["fold"] for r in records]
    assert any(r["fold"] != i % FOLDS for i, r in enumerate(records))


@pytest.mark.parametrize("edit", [[], [0], [0, -1], [False, 1], [0, 2, 2], [0, 2, 3, 4]])
def test_bad_key_or_membership_is_not_a_new_cohort(edit):
    with pytest.raises(ValueError):
        split_study.partition(source(), [edit, *links()[1:]], "titles", 0)


def test_independent_reference_learns_one_displayed_confirmation_per_task_only():
    pool = Pool(tuple(range(7)), tuple((float(i),) for i in range(7)),
                {"raw": list(range(7))})
    cases = [Entry(pool, frozenset([1, 6]), i % FOLDS) for i in range(20)]
    cases[0] = replace(cases[0], gold=frozenset([6]))
    used = []

    def fit(training, targets):
        used.append([t.fold for t in training])
        assert all(t.gold == {1} for t in training)
        return [list(reversed(p.ids)) for p in targets], {}

    reference = split_study.reference(cases, [{"fixed": "raw"}] * FOLDS, fit=fit)
    assert reference[0] == [1]
    assert all(x == [1, 6] for x in reference[1:])
    for held, history in enumerate(used):
        team = crossfit(held)[1]
        assert set(history) == set(team) and len(history) == 12 - int(0 in team)


def test_stability_requires_both_allocations_and_keeps_a_failed_split():
    def trial(signal, gained, lost):
        return {"signal": signal, "arms": {"shown": {"gained": gained, "lost": lost}}}

    runs = {f"{name}-{i}": trial(i > 0, 4, 2) for name in ("questions", "titles")
            for i in range(5)}
    assert split_study.stability(runs) == {"questions": 4, "titles": 4, "stable": True}
    assert not split_study.stability({**runs, "questions-1": trial(False, 4, 2)})["stable"]
    assert not split_study.stability({**runs, "titles-0": trial(False, 1, 2)})["stable"]
    with pytest.raises(ValueError):
        split_study.stability(dict(list(runs.items())[1:]))


def test_changed_baseline_assignment_and_recycled_approval_are_rejected(monkeypatch):
    with pytest.raises(ValueError, match="baseline"):
        split_study.measure([], [], {"positions": [{"visible": [1, 7]}], "reference": "old"})
    rows = source()
    graph = links()
    name = split_study.NAME
    original = {"studies": {name: {"rows": rows}}}
    _, groups = split_study.title_folds([{str(i)} for i in range(len(graph))])
    control = {"studies": {name: {"titles": groups}}, "ranking": hash_value(original)}
    runs = {}
    for key, (mode, seed) in split_study.KEYS.items():
        _, _, design = split_study.partition(rows, graph, mode, seed)
        runs[key] = {"design": design, "log": [{"proofs": [{"event": f"approval-{key}"}]}]}
    data = {"source": name, "ranking": control["ranking"], "protocol": split_study.PROTOCOL,
            "runs": runs, "links": graph}

    def score(*args):
        return {"signal": False, "arms": {"shown": {"gained": 2, "lost": 2}}}

    monkeypatch.setattr(split_study, "measure", score)
    assert split_study.replay(data, original, control)["verified"] == 10
    with pytest.raises(ValueError, match="Grouping"):
        split_study.replay({**data, "links": graph[::-1][:-1] + [graph[-1]]}, original, control)
    runs["titles-2"]["log"] = runs["questions-2"]["log"]
    with pytest.raises(ValueError, match="Repeated"):
        split_study.replay(data, original, control)
