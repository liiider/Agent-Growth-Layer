"""Close the writer before opening the independently staged new-work directory."""

from copy import deepcopy
from pathlib import Path

import pytest

from benchmark.protocol import hash_value
from scripts.value import window_pack as pack
from scripts.value.robust_study import save


def test_only_the_three_history_folds_reach_the_writer():
    cohort = [{"id": str(i), "fold": i, "workflow": "x", "signs": {"end": "gt"},
               "expert": "left", "hits": ["old"], "question": str(i)} for i in range(5)]
    grades = {str(i): {"winner": "right", "marks": "do not copy"} for i in range(5)}
    older = pack.history(0, cohort, grades)
    assert [r["id"] for r in older] == ["2", "3", "4"]
    assert all(r.keys() == {"id", "fold", "workflow", "winner", "signs"} for r in older)
    grades["0"]["winner"] = grades["1"]["winner"] = "left"
    assert older == pack.history(0, cohort, grades)


def test_writer_never_needs_the_new_task_and_only_emits_aggregates(tmp_path: Path):
    old = [{"id": str(i), "fold": i, "workflow": "x", "signs": {"end": "gt"},
            "winner": "right"} for i in (2, 3, 4)]
    save(tmp_path / "source.json", {"fold": 0, "prior": old})
    pack.write(tmp_path)
    files = tmp_path / "recipient"
    rules = pack.load(files / "methods.json")
    assert rules == {"x": ["end", "smaller"]}
    counts = pack.load(files / "counts.json")
    assert counts["x"][hash_value(old[0]["signs"])]["counts"]["right"] == 3
    assert {p.name for p in files.iterdir()} == {"methods.json", "counts.json"}
    meta = pack.load(tmp_path / "writer.json")
    assert meta["prior"] == hash_value(old) and meta["methods"] == hash_value(rules)
    assert meta["counts"] == hash_value(counts) and meta["elapsed_us"] > 0
    assert len(meta["process"]) == 32


def test_new_task_contains_only_current_authored_material_and_opaque_routing_key():
    docs = ["Alpha\nAlpha (1900–1980) was born here.",
            "Beta\nBeta (1902–1989) was born there.", "No\n0", "Old\nX", "C\nY"]
    item = {"question": "Who was born earlier, Alpha or Beta?", "passages": {"B": docs}}
    goal = pack.current("id", item)
    assert goal["signs"] == {"start": "lt", "end": "lt", "span": "lt"}
    assert goal["options"] == ["Alpha", "Beta"]
    assert goal["workflow"] == hash_value(("born", "earlier"))
    assert "answer" not in goal and "expert" not in goal and "hits" not in goal
    invalid = deepcopy(item)
    invalid["question"] = "Who?"
    with pytest.raises(ValueError):
        pack.current("id", invalid)
