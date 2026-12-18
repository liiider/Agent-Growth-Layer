from copy import deepcopy

import pytest

from scripts.value.decisions import public
from scripts.value.semantic import evaluate_routes, material, summarize


def test_semantic_challenge_accepts_text_only_and_handles_missing_coverage():
    cases = public()
    texts = material(cases)
    assert len(texts["question"]) == 48
    vectors = {q: (0.6, 0.8) for group in texts.values() for q in group}
    shared = {(c["id"], i): None for c in cases for i in range(4)}
    routes = evaluate_routes(cases, vectors, shared)
    assert len(routes) == 48
    assert all(r["one"]["confident"] is None for r in routes)
    totals = summarize(cases, routes, "one", "confident")
    assert totals["deferred"] == 48
    assert totals["correct"] == totals["wrong"] == totals["stable_rules"] == 0
    with pytest.raises(ValueError):
        summarize(cases, routes[:-1], "one", "pair")
    corrupted = deepcopy(routes)
    corrupted[0]["one"]["pair"] = "unknown"
    with pytest.raises(ValueError):
        summarize(cases, corrupted, "one", "pair")
    without_answers = deepcopy(cases)
    for case in without_answers:
        for probe in case["probes"]:
            probe.pop("gold")
        for name in ("target", "default", "initial"):
            case.pop(name)
    assert material(without_answers) == texts
    assert evaluate_routes(without_answers, vectors, shared) == routes
