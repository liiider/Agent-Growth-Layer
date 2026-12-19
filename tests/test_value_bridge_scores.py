"""Composed comparisons include every reader and every fallback."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import bridge_scores as score


def call(key, arm, exact=True, paid=101):
    return {"id": key, "arm": arm, "input_tokens": paid, "output_tokens": 2,
            "elapsed_us": paid, "prompt_sha256": hash_value([key, arm]),
            "answer_sha256": hash_value([key, exact]), "prediction": 1,
            "reference": 1, "exact": exact, "overlap": int(exact),
            "abstained": False, "finish": "stop", "passages": 1}


def test_one_real_call_can_serve_multiple_routes_but_each_route_pays_for_its_use():
    info = {"link_us": 7, "term_us": 5, "id": "one"}
    receipt = {"hits": ["B", "F"], "us": 11}
    decisions = {"actions": {"C": "L", "K": "F"}, "us": {"C": 13, "K": 17}}
    models = {k: call("one", k) for k in "BFP"}
    models["L"] = models["P"]
    before = deepcopy(models)
    answers = score.expand(info, receipt, decisions, models)
    assert answers["L"]["elapsed_us"] == 108 and answers["P"]["elapsed_us"] == 101
    assert answers["C"]["elapsed_us"] == 137 and answers["K"]["elapsed_us"] == 141
    assert answers["K"]["present"] and not answers["C"]["present"]
    assert answers["C"]["prompt_sha256"] == models["P"]["prompt_sha256"]
    assert answers["C"]["arm"] == "C" and answers["C"]["route"] == "L"
    assert before == models


def test_with_only_model_answers_the_paired_threshold_has_no_direct_requirement():
    old = [call(str(i), "B", paid=100) for i in range(5)]
    cheap = [call(str(i), "F", paid=50) for i in range(5)]
    assert score.short_vs(old, cheap, list(range(5)))["passed"]
    expensive = [call(str(i), "F", paid=51) for i in range(5)]
    assert not score.short_vs(old, expensive, list(range(5)))["passed"]
    old[1] = call("1", "B", False, 100)
    assert score.short_vs(old, expensive, list(range(5)))["passed"]
    cheap[2] = call("2", "F", False, 50)
    assert score.short_vs(old, cheap, list(range(5)))["passed"]
    cheap[0] = call("0", "F", False, 50)
    assert not score.short_vs(old, cheap, list(range(5)))["passed"]


def test_full_decision_requires_every_question_once_and_counts_new_errors():
    baseline = {str(i): call(str(i), "B") for i in range(10)}
    work = {i: int(i) % 5 for i in baseline}
    operations = {k: [dict(call(str(i), k, k != "V" or i > 0, paid=1), direct=True)
                      for i in range(5)] for k in "RV"}
    reduced = {k: [call(str(i), k, paid=25) for i in range(5, 10)] for k in "BFPLKC"}
    result = score.whole(baseline, work, operations, reduced)
    assert result["arms"]["VC"]["n"] == 10 and result["arms"]["VC"]["exact"] == 9
    assert result["vs"]["RK"]["lost"] == 1 and not result["architecture"]
    assert result["arms"]["RL"]["exact"] == 10
    reduced["F"][0] = call("3", "F")
    with pytest.raises(ValueError):
        score.whole(baseline, work, operations, reduced)
