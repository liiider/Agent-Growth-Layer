from collections import Counter

import pytest

from scripts.value.candidates import Pool
from scripts.value.ranking import Entry
from scripts.value.robustness import assignments, corrupt, diagnostics, title_folds


def cohort():
    pool = Pool(tuple(range(8)), tuple((float(i),) for i in range(8)), {})
    return [Entry(pool, frozenset({index % 8}), index % 5) for index in range(40)]


def test_same_supporting_title_or_indirect_chain_never_crosses_the_partition():
    titles = [{"one", "two"}, {"two", "three"}, {"four", "three"}]
    titles.extend([{str(i)} for i in range(8)])
    split, info = title_folds(titles)
    assert split[0] == split[1] == split[2]
    assert info["largest"] == 3 and info["groups"] == 9
    assert set(split) == set(range(5))
    assert max(Counter(split).values()) == 3
    assert title_folds(titles) == (split, info)
    with pytest.raises(ValueError):
        title_folds([{"same"}] * 8)


def test_placebo_labels_preserve_training_pool_and_positive_counts():
    data = cohort()
    changed = corrupt(data)
    assert all(len(row.gold) == 1 for row in changed)
    assert any(a.gold != b.gold for a, b in zip(data, changed, strict=True))
    assert all(a.pool == b.pool for a, b in zip(data, changed, strict=True))
    assert corrupt(data) == changed


def test_language_and_question_ids_are_unnecessary_for_diagnostic_fits():
    data = cohort()
    groups = assignments(data, 0)
    assert set(groups) == {"permuted", "worker_b", "worker_c",
                           "n5", "n20", "n50", "n100", "n200"}
    assert len(groups["n5"]) == 5 and len(groups["n200"]) == 24
    assert all(0 not in {r.fold for r in subset} for subset in groups.values())
    assert all(1 not in {r.fold for r in subset} for subset in groups.values())

    def fit(train, targets):
        assert all(not hasattr(p, "gold") for p in targets)
        return [[0, 1] for _ in targets], {"artifact": "z" * 64}

    rows, sizes = diagnostics(data, data[:11], None, fit=fit)
    assert len(rows) == len(data)
    assert sizes["cross"] == [11]
    assert sizes["worker_b"] == [8] * 5
    assert sizes["n5"] == [5] * 5
    assert all(set(row) == set(groups) | {"cross"} for row in rows)


def test_outside_training_excludes_the_target_entirely_and_stays_within_task_type():
    from scripts.value.robust_study import outside_entries

    examples = {name: cohort() for name in ("hotpotqa", "2wikimultihopqa", "musique",
                                          "locomo", "longmemeval")}
    examples["hotpotqa"] = examples["hotpotqa"] * 20
    actual = outside_entries(examples, "musique")
    assert len(actual) == 640
    assert not {id(r) for r in examples["musique"]}.intersection(id(r) for r in actual)
    dialogue = outside_entries(examples, "locomo")
    assert {id(r) for r in dialogue} == {id(r) for r in examples["longmemeval"]}
    assert dialogue == outside_entries(examples, "locomo")


def test_archive_rejects_a_missing_fit_or_a_shortened_history():
    from scripts.value.robust_study import verify_sizes

    rows = [{"fold": i % 5} for i in range(40)]
    sizes = {key: [len(obs)] * 5 for key, obs in assignments(cohort(), 0).items()}
    sizes["cross"] = [23]
    verify_sizes(rows, sizes, 23, None)
    sizes["n200"][3] -= 1
    with pytest.raises(ValueError):
        verify_sizes(rows, sizes, 23, None)
