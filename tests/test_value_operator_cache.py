import pytest

from benchmark.protocol import hash_value
from scripts.value import operator_cache as cache
from scripts.value.decisions import Row


def row(k="item1", f=0, sign="lt", prior=None) -> Row:
    return {"id": k, "workflow": hash_value(["born", "later"]), "fold": f,
            "signs": {"start": sign, "end": "eq"}, "picks": {"N": prior, "G": None, "L": None}}


def test_only_operation_is_shared_never_last_outcome():
    assert cache.answer("A", {"start": "lt"}) == "left"
    assert cache.answer("A", {"start": "gt"}) == "right"
    assert cache.answer("B", {"start": "gt"}) == "left"
    assert cache.answer("C", {"end": "gt"}) == "right"
    assert cache.answer("D", {"end": "lt"}) == "right"
    assert cache.answer("F", {"span": "lt"}) == "right"
    for letter in cache.CHOICES:
        assert cache.answer(letter, {}) is None
        assert cache.answer(letter, dict.fromkeys(("start", "span", "end"), "eq")) is None
    with pytest.raises(ValueError):
        cache.answer("X", {})


def test_operation_prompt_contains_only_the_intent_not_names_or_relations():
    item: Row = {"id": "item1", "question": "Who was born later, Redwood or Gold?",
                 "passages": {"B": ["Redwood\nBorn 2001.", "Gold\nBorn 1999."]}}
    q: Row = {**row(), "question": hash_value(item["question"]),
              "source": hash_value(item["passages"]["B"])}
    intents = cache.cues([q], {q["id"]: item})
    assert intents == {q["workflow"]: ["born", "later"]}
    requests = cache.schedule([q], intents)
    assert [event.kind for event in requests].count("Q") == 1
    for event in requests:
        text = str(event.prompt)
        assert "born later" in text and "Redwood" not in text and "2001" not in text
        assert ("START" in text) == (event.kind == "V")
    with pytest.raises(ValueError):
        cache.schedule([q], {q["workflow"]: ["bad"]})
    with pytest.raises(ValueError):
        cache.cues([{**q, "source": "incorrect"}], {q["id"]: item})


def test_independent_folds_and_answer_cache_symmetry():
    items = [row(), row("item2", sign="gt"), row("item3", f=1),
             row("item4", f=2, prior="left")]
    intents = {items[0]["workflow"]: ["born", "later"]}
    stream = cache.schedule(items, intents)
    assert len(stream) == 3 + 3 + 2
    plans = {e.key: "B" if e.kind != "V" else "A" for e in stream}
    outputs = {r["id"]: "left" for r in items}
    first = cache.process(items, plans, outputs)
    a, b, c, d = first
    assert a["X"]["side"] == "right" and b["X"]["side"] == "left"
    assert a["X"]["paid"] and not b["X"]["paid"] and c["X"]["paid"]
    assert a["D"]["side"] == "left" and b["D"]["side"] == "right"
    assert a["V"]["side"] == "left" and b["V"]["side"] == "right"
    assert a["D"]["paid"] and not b["D"]["paid"]
    assert d["X"]["side"] == "left" and not d["X"]["paid"] and d["C"]["paid"]
    assert a["U"]["paid"] and b["U"]["paid"]


def test_invalid_choices_cannot_produce_a_direct_result():
    x = row()
    entries = cache.schedule([x], {x["workflow"]: ["born", "later"]})
    plans = {e.key: "G" if e.kind != "V" else "C" for e in entries}
    decisions, = cache.process([x], plans, {"item1": "neither"})
    assert all(decisions[k]["side"] is None for k in "XZHVUC")
    assert decisions["D"]["side"] == "neither"
