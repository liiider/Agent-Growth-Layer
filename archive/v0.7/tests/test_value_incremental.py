from itertools import product

import pytest

from scripts.value import incremental as inc
from scripts.value import procedures as ops
from scripts.value.decisions import Row


def row(i, winner="left", **signs) -> Row:
    return dict(id=f"r{i}", workflow="choose", role="direct", worker=f"w{i%2+1}",
                winner=winner, signs=signs)


def fixture():
    history = [row(0, due="lt"), row(1, "right", due="gt"), row(2, due="lt"),
               {**row(3), "workflow": "other"}]
    tasks = [dict(id="q", workflow="choose", role="linked", signs={"due": "gt"})]
    return history, tasks, [row(4, "neither", due="gt"), row(5, due="gt")]


def test_cached_contributions_recover_every_sdk_field_and_digest():
    rows = []
    for i, (winner, a, b) in enumerate(product(("left", "right", "neither"),
                                              ("lt", "eq", "gt"), ("lt", "eq", "gt"))):
        rows.append(row(i, winner, x=a, y=b))
    for subset in (rows, rows[:1], rows[::3], rows[::-1]):
        assert inc.cached([inc.prepare(r) for r in subset]) == ops._fit(subset)["choose"]
    with pytest.raises(ValueError):
        inc.cached([inc.prepare(rows[0])] * 2)
    with pytest.raises(ValueError):
        inc.cached([inc.prepare(row(i, **{f"c{i}": "lt"})) for i in range(17)])
    with pytest.raises(ValueError):
        inc.prepare(row(0, due="invalid"))


def test_every_version_including_source_only_changes_agrees():
    history, tasks, updates = fixture()
    for mode in ("add", "remove", "worker"):
        sequence = inc.schedule(history, updates, mode)
        runs = [inc.simulate(history, tasks, sequence, mode, variant) for variant in inc.VARIANTS]
        assert all(r == runs[0] for r in runs)
        if mode == "add":
            assert runs[0][1][1] == [("q", "linked", "right", None)]
            assert runs[0][2][1] == []
        if mode == "remove":
            assert "other" not in runs[0][-1][0]


def test_duplicate_history_and_invalid_actions_fail():
    history, tasks, updates = fixture()
    for variant in inc.VARIANTS:
        with pytest.raises(ValueError):
            inc.simulate(history, tasks, [[history[0]]], "add", variant)
        with pytest.raises(ValueError):
            inc.simulate(history, tasks, [updates], "remove", variant)
        with pytest.raises(ValueError):
            inc.simulate(history + history, tasks, [], "add", variant)
    with pytest.raises(ValueError):
        inc.simulate(history, tasks, [], "worker", "bad")
