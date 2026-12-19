import pytest

from scripts.value import positive as p
from scripts.value.decisions import Row


def make(key, fold, signs, **extra) -> Row:
    return {"id": key, "fold": fold, "signs": signs, "role": "direct",
            "workflow": "task", "expert": None, **extra}


def test_compose_only_earlier_authorized_work_by_fold():
    records = [
        make("target", 0, {"start": "lt", "end": "lt"}),
        make("ignored", 1, {"start": "gt"}),
        make("a", 2, {"start": "lt"}), make("b", 3, {"start": "gt"}),
        make("c", 4, {"start": "lt"}), make("d", 4, {"start": "lt"}, workflow="other"),
    ]
    labels = dict(a="left", b="right", c="left", d="right")
    history = p.history(0, records, labels)
    assert len(history["task"]) == 2
    assert sum(sum(item["counts"].values()) for item in history["task"].values()) == 3
    hits = list(history["task"])
    out, _ = p.interpret(records[0], history["task"], hits)
    assert out == {"G": "left", "T": None, "L": None, "N": "left", "J": "left", "A": None}
    with pytest.raises(ValueError):
        p.history(0, records, {**labels, "target": "right"})
    with pytest.raises(ValueError):
        p.history(0, records, {**labels, "ignored": "left"})
    with pytest.raises(ValueError):
        p.interpret(records[0], history["task"], hits * 2)


def test_no_teaching_falls_back_and_exact_cache_behaves_like_mirror():
    q = make("t", 0, {"start": "lt"}, expert="left")
    out, _ = p.interpret(q, {}, [])
    assert out["A"] == "left" and all(not out[k] for k in "TLNGJ")
    past = make("a", 2, {"start": "lt"})
    rows = p.history(0, [past], {"a": "left"})["task"]
    data, _ = p.interpret(q, rows, list(rows))
    assert data["T"] == data["L"] == data["N"] == data["J"] == "left"
    assert data["G"] is None
    flipped, _ = p.interpret({**q, "signs": {"start": "gt"}}, rows, list(rows))
    assert flipped["L"] == "right" and flipped["T"] is None


def test_mem0_prompt_only_sees_same_task_verified_patterns():
    item = make("t", 0, {"start": "lt"})
    old = [make("a", 3, {"start": "gt"}), make("b", 4, {"start": "gt"})]
    table = p.history(0, old, {"a": "left", "b": "right"})["task"]
    hints = [table[k] for k in table]
    before = p.prompt(item, "Which is older?", ["A1", "B2"], [])
    now = p.prompt(item, "Which is older?", ["A1", "B2"], hints)
    assert "A1" in str(before) and "B2" in str(now)
    assert "A=1" not in str(before) and "A=1" in str(now) and "B=1" in str(now)
    assert p.prompt({**item, "expert": "left"}, "Which is older?", ["A1", "B2"], hints) == now
    assert "unknown" not in str(p.relation(item["signs"]))
    assert len(p.relation({"start": "gt"})) > 0
