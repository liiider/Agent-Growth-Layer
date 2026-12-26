"""The linked reader is bound to the same five documents as its upstream reader."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import answers, bridge_run


def example():
    docs = ["File\nOne source.", "Other\nSupplier.", "City\nRecord.", "D\nPlace", "E\nTitle"]
    return {"id": "id", "question": "Who sent File?", "passages": {"B": docs}}


def test_same_input_is_billed_once_and_replay_checks_source_and_question():
    example_one = example()
    item, lock = bridge_run.frame(example_one, 3)
    assert lock["link"] == []
    assert lock["prompts"]["L"] == lock["prompts"]["P"]
    assert {r[0][1] for r in bridge_run.schedule([item], set())} == {"P", "F"}
    assert [r[0] for r in bridge_run.schedule([item], {"id"})] == [("id", "F")]
    assert bridge_run.frame(example_one, 3, lock) == (item, lock)
    assert hash_value(answers.render(example_one, "B")) == lock["prompts"]["B"]
    changed = deepcopy(example_one)
    changed["question"] += "!"
    with pytest.raises(ValueError):
        bridge_run.frame(changed, 3, lock)
    lock["link_us"] = False
    with pytest.raises(ValueError):
        bridge_run.frame(example_one, 3, lock)


def test_distinct_prompts_get_different_calls_and_prior_grades_are_rechecked():
    src = example()
    src["passages"]["B"][0] = "File\nSigned by Other."
    item, lock = bridge_run.frame(src, 1)
    assert lock["link"] == [0, 1]
    assert len(list(bridge_run.schedule([item], {"id"}))) == 1
    src["passages"]["B"][0] = "File\nSigned by City."
    item, lock = bridge_run.frame(src, 1)
    assert lock["link"] == [0, 2]
    assert len(list(bridge_run.schedule([item], set()))) == 3
    assert len(list(bridge_run.schedule([item], {"id"}))) == 2
    truth = {"id": {"references": ["Record"]}}
    labels = bridge_run.locate([item], truth)
    assert labels["id"]["hits"] == ["B", "L"]
    assert labels == bridge_run.locate([item], truth, labels)
    labels["id"]["hits"] = ["B"]
    with pytest.raises(ValueError):
        bridge_run.locate([item], truth, labels)


def test_bound_reader_does_not_remove_or_substitute_a_repeated_prompt():
    items = [bridge_run.frame(example(), 1)[0]]
    calls = [{"id": key, "arm": arm, "prompt_sha256": hash_value(prompt),
              "reply": "Supplier", "elapsed_us": 121, "input_tokens": 99,
              "output_tokens": 2, "finish": "stop"}
             for (key, arm), prompt in bridge_run.schedule(items, set())]
    truth = {"id": {"references": ["Supplier"]}}
    rows = bridge_run.mark(items, calls, truth, set())
    assert len(rows) == 2 and all(r["exact"] for r in rows)
    with pytest.raises(ValueError):
        bridge_run.mark(items, calls[:-1], truth, set())
    calls[0]["prompt_sha256"] = "4" * 64
    with pytest.raises(ValueError):
        bridge_run.mark(items, calls, truth, set())
