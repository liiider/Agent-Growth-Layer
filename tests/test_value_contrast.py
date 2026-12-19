from dataclasses import replace

import pytest

from scripts.value import contrast
from scripts.value.decisions import public
from scripts.value.semantic import vectors_from
from scripts.value.strong import evidence


@pytest.fixture(scope="module")
def vectors():
    return vectors_from(public(), evidence())


def test_changing_recipient_answers_and_neighbor_cannot_change_a_prompt(vectors):
    case = public()[0]
    session = contrast.handoff(case, 0, vectors)
    probe = case["probes"][2]["task"]
    revised = {**case, "probes": case["probes"][:2] + [
        {"task": probe, "gold": "canary-label"}, {"task": "hidden-other-case"},
    ], "target": "unseen", "default": "hidden"}
    assert contrast.handoff(revised, 0, vectors) == session
    for method in contrast.METHODS:
        messages, codes = contrast.prompt(session, probe, "012", method, vectors)
        assert len(codes) == 3 and codes.keys() == set("ABC")
        assert ("defer" in codes.values()) == (method in contrast.GUARDED)
        assert all("hidden" not in m["content"] and "canary" not in m["content"] for m in messages)
        assert not any(case["probes"][3]["task"] in m["content"] for m in messages)


def test_historical_order_and_recipient_menu_do_not_change_retrieval(vectors):
    case = public()[1]
    session = contrast.handoff(case, 2, vectors)
    revised = {**case, "probes": case["probes"][:2] + case["probes"][::-1][:2]}
    assert contrast.handoff(revised, 2, vectors) == session
    task = case["probes"][1]["task"]
    advice = contrast.quick(session, task, vectors)
    assert advice.keys() == {"example", "clause", "average", "mismatch"}
    assert advice["example"] != advice["mismatch"]
    for method in contrast.METHODS:
        normal, a = contrast.prompt(session, task, "012", method, vectors)
        reverse, b = contrast.prompt(session, task, "210", method, vectors)
        assert a["A"] == b["C"] and a["C"] == b["A"]
        assert normal[0] == reverse[0]
    with pytest.raises(ValueError):
        contrast.prompt(session, task, "210", "bad", vectors)
    with pytest.raises(ValueError):
        contrast.quick(replace(session, examples=()), task, vectors)


def test_two_distinct_reviewed_outcomes_in_the_current_menu_are_required(vectors):
    case = public()[2]
    with pytest.raises(ValueError):
        contrast.handoff({**case, "probes": [case["probes"][0]] * 4}, 0, vectors)
    with pytest.raises(ValueError):
        contrast.handoff(case, 1, vectors)
    with pytest.raises(ValueError):
        contrast.handoff({**case, "actions": {}}, 2, vectors)
