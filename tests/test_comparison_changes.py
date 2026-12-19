from itertools import product
from typing import Any

import pytest
from agent_growth.comparisons import index_comparisons, review_comparisons

SCOPE = dict(workflow="orders", revision="a" * 64)


def fit(field="due", *, reverse=False, n=3, tie=False):
    rows = []
    for i in range(n):
        lt = i % 2 == 0
        signs = {field: "lt" if lt else "gt"}
        if tie:
            signs["other"] = signs[field]
        rows.append(dict(**SCOPE, run_id=f"learn{i}", signs=signs,
                         winner="left" if lt != reverse else "right"))
    return review_comparisons(rows)


def task(i, **signs) -> dict[str, Any]:
    return dict(**SCOPE, run_id=f"item{i}", role="sales" if i % 2 else "support", signs=signs)


def results(report):
    return [(x.run_id, x.role, x.before, x.after) for x in report.changes]


def test_comparison_changes_include_formerly_unanswered_tasks_and_both_roles():
    rows = [task(0, due="lt"), task(1, due="lt"), task(2, other="lt"),
            task(3, due="gt", other="lt"), task(4, due="eq")]
    index = index_comparisons(rows)
    assert index == index_comparisons(rows[::-1])
    rows[0]["signs"]["due"] = "gt"
    rows[2]["role"] = "other"
    old, new = fit(), fit("other")
    report = index.compare(before=old, after=new)
    assert index.run_ids == tuple("item" + str(i) for i in range(5))
    assert report.before_history == old.history_sha256
    assert report.after_history == new.history_sha256
    assert report.batch_sha256 == index.batch_sha256 and report.examined == 4
    assert results(report) == [
        ("item0", "support", "left", None), ("item1", "sales", "left", None),
        ("item2", "support", None, "left"), ("item3", "sales", "right", "left"),
    ]


def test_changed_evidence_with_same_answers_does_not_clear_the_source_alert():
    index = index_comparisons([task(0, due="lt"), task(1)])
    old, new = fit(n=5), fit(n=4)
    same = index.compare(before=old, after=new)
    assert same.examined == 0 and not same.changes
    assert same.before_history != same.after_history and len(index.run_ids) == 2
    assert results(index.compare(before=None, after=old)) == [("item0", "support", None, "left")]
    assert results(index.compare(before=old, after=None)) == [("item0", "support", "left", None)]
    assert index.compare(before=fit(n=2), after=None).changes == ()


def test_all_ordinal_inputs_match_separate_full_replays():
    rows = []
    for left, right in product((None, "lt", "gt", "eq"), repeat=2):
        signs = {k: v for k, v in {"due": left, "other": right}.items() if v}
        rows.append(task(len(rows), **signs))
    index = index_comparisons(rows)
    plans = [None, fit(), fit(n=2), fit(reverse=True), fit(tie=True), fit("other")]
    for before, after in product(plans, repeat=2):
        report = index.compare(before=before, after=after)
        wanted = []
        for row in rows:
            a, b = [p.preview(**SCOPE, signs=row["signs"]) if p else None
                    for p in (before, after)]
            if a != b:
                wanted.append((row["run_id"], row["role"], a, b))
        assert results(report) == sorted(wanted)


def test_index_requires_one_trusted_scope_unique_requests_and_no_labels():
    x, y = task(0, due="gt"), task(1)
    for rows in ([], [x, x], [{**x, "winner": "right"}], [{**x, "role": "Sales!"}],
                 [task(0, due="bad")], [x, {**y, "workflow": "w2"}],
                 [x, {**y, "revision": "e" * 64}]):
        with pytest.raises(ValueError):
            index_comparisons(rows)
    for key, value in [("revision", "3" * 64), ("workflow", "w2")]:
        plan = fit().model_copy(update={key: value})
        with pytest.raises(ValueError):
            index_comparisons([x]).compare(before=plan, after=plan)
    with pytest.raises(ValueError):
        index_comparisons([x]).compare(before=fit(), after=x.get("role"))
