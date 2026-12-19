"""Historical knowledge, in-window parsing and automatic execution are different conditions."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import windows as w


def task():
    return {"id": "new", "options": ["Example Alpha", "Example Beta"],
            "question": "Who was born first, Example Alpha or Example Beta?",
            "workflow": hash_value(("born", "first")), "signs": {"start": "gt"}}


def teaching():
    return [{"id": str(i), "fold": i, "workflow": task()["workflow"],
             "winner": "left" if i != 3 else "right",
             "signs": {"start": "lt" if i != 3 else "gt"}} for i in (2, 3, 4)]


def test_receipt_has_no_target_question_or_titles_and_only_describes_a_method():
    current = task()
    receipt, rules = w.teach(0, teaching())
    assert rules == {current["workflow"]: ["start", "smaller"]}
    assert "Example" not in str(receipt) and "born" not in str(receipt)
    assert w.manual(current) == ["start", "smaller"]
    with pytest.raises(ValueError):
        w.teach(2, teaching())
    with pytest.raises(ValueError):
        w.teach(0, [*teaching(), *teaching()])
    with pytest.raises(ValueError):
        w.teach(0, [{**teaching()[0], "question": "not permitted"}])
    current["workflow"] = "wrong"
    with pytest.raises(ValueError):
        w.manual(current)


def test_clean_roles_and_no_outcome_can_be_passed_to_a_reader():
    current = task()
    records, guides = w.teach(0, teaching())
    frozen = deepcopy(current)
    seen = {current["id"]: list(records[current["workflow"]])}
    results = {k: w.messages(current, k, {}, {}) for k in "FHZ"}
    results.update({k: w.messages(current, k, records, seen) for k in "MJ"})
    results.update({k: w.messages(current, k, guides, {}) for k in "GD"})
    assert results["H"] == results["G"] != results["F"]
    for k, messages in results.items():
        assert [m["role"] for m in messages] == ["system", "user"]
        text = messages[1]["content"]
        assert "Example Alpha" in text and "START A>B" in text
        assert ("born" in text) == (k in "FMHG")
        assert ("Verified examples" in text) == (k in "MJ")
        assert ("smaller START" in text) == (k in "GHD")
    assert current == frozen
    assert w.messages(current, "G", {}, {}) == results["F"]
    assert w.messages(current, "D", {}, {}) == results["Z"]
    with pytest.raises(ValueError):
        w.messages({**current, "winner": "right"}, "F", {}, {})
    with pytest.raises(ValueError):
        w.messages(current, "H", guides, {})
    with pytest.raises(ValueError):
        w.messages(current, "G", {current["workflow"]: ["start", "right"]}, {})
    with pytest.raises(ValueError):
        w.messages(current, "M", records, {"new": ["bad"]})


def test_guidance_cannot_change_with_the_requested_pair_or_pick_a_side():
    _, guides = w.teach(0, teaching())
    current = task()
    left = w.messages(current, "G", guides, {})
    current["signs"] = {"start": "lt"}
    right = w.messages(current, "G", guides, {})
    assert left[1]["content"].replace("A>B", "A<B") == right[1]["content"]
    altered = teaching()
    for r in altered:
        r["winner"] = "right" if r["winner"] == "left" else "left"
    _, flipped = w.teach(0, altered)
    assert flipped[current["workflow"]] == ["start", "larger"]
    assert w.messages(current, "G", flipped, {}) != right
    assert w.messages(current, "H", {}, {}) == right
