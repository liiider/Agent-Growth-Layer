from copy import deepcopy
from io import StringIO
from json import loads

import pytest

from benchmark.protocol import hash_value
from scripts.value.answer_sources import prompts_for
from scripts.value.answers import collect, grade
from scripts.value.costing import collect_new, grade_new, measure, schedule, thresholds


def fixtures():
    items = []
    for i in range(3):
        context = prompts_for(
            "Which city?", ["Paris", "Nice", "Cannes", "Lille", "Tours"],
            {"R": [1, 0, 4, 3, 2], "S": [1, 2, 3, 0, 4], "P": [4, 3, 0, 2, 1],
             "T": [0, 2, 1, 4, 3]},
        )
        items.append({"id": hash_value(i), **context})
    rules = {"plans": [{"candidate": 2, "baseline": 5}, {"candidate": None, "baseline": 5},
                       {"candidate": None, "baseline": 4}],
             "folds": [0, 1, 2], "evidence_preserved": True}
    return items, {r["id"]: ["Paris"] for r in items}, rules


def choose(messages):
    words = len(messages[1]["content"].split())
    return {"reply": "Paris" if "Paris" in messages[1]["content"] else "Nice",
            "input_tokens": words, "output_tokens": 1, "elapsed_us": words * 1000,
            "finish": "stop"}


def test_cost_trial_mixes_only_proposed_arms_and_reuses_the_same_fallback():
    items, refs, rule = fixtures()
    prompts = list(schedule(items, rule))
    assert len(prompts) == 6
    shown = {k[1]: prompt[1]["content"] for k, prompt in prompts if k[0] == hash_value(0)}
    assert shown["B"].endswith("Nice\n\nCannes\n\nLille\n\nParis\n\nTours")
    assert shown["I"].endswith("Tours\n\nLille")
    assert shown["D"].endswith("Paris\n\nCannes")
    assert shown["L"].endswith("Nice\n\nCannes")
    assert shown["T"].endswith("Paris\n\nCannes\n\nNice\n\nTours\n\nLille")
    assert prompts[-1][0] == (hash_value(2), "B")

    log, new = StringIO(), StringIO()
    collect(items, choose, log)
    original = grade(items, refs, [loads(line) for line in log.getvalue().splitlines()])
    collect_new(items, rule, choose, new)
    calls = [loads(line) for line in new.getvalue().splitlines()]
    observed = grade_new(items, rule, refs, calls)
    summary = measure(rule, original, observed)
    assert summary["n"] == 3 and summary["eligible"] == 1 and summary["calls"] == 6
    assert summary["overall"]["D"]["passages"] == 11
    assert summary["overall"]["B"]["passages"] == 14
    assert summary["compressed"]["D"]["em"] == 1
    assert summary["compressed"]["I"]["em"] == 0
    assert summary["repeated"]["T"]["same_input"] == 1
    assert not summary["savings"]
    with pytest.raises(ValueError):
        measure(rule, original, observed[::-1])
    with pytest.raises(ValueError):
        grade_new(items, rule, refs, calls[1:])
    bad = deepcopy(observed)
    next(r for r in bad if r["arm"] == "T")["prompt_sha256"] = "e" * 64
    with pytest.raises(ValueError):
        measure(rule, original, bad)


def test_cost_thresholds_include_time_f1_and_evidence_even_if_team_answers_win():
    base = {"em": 0.7, "f1": 0.75, "input_tokens": 1000, "elapsed_us": 1000}
    new = {**base, "em": 0.69, "f1": 0.74, "input_tokens": 700, "elapsed_us": 750}
    assert thresholds(base, new, True)
    assert not thresholds(base, new, False)
    for key, value in (("input_tokens", 701), ("elapsed_us", 751), ("em", 0.68), ("f1", 0.73)):
        assert not thresholds(base, {**new, key: value}, True)
