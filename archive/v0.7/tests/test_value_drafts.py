from copy import deepcopy

import pytest

from scripts.value.authors import collect, reconstruct, summarize
from scripts.value.decisions import public
from scripts.value.drafts import align, prompts
from scripts.value.strong import evidence, fields


def test_assignments_preserve_distinct_actions_and_refuse_a_tie():
    vectors = {"part1": (1.0, 0.0), "part2": (0.0, 1.0), "a": (1.0, 0.0),
               "b": (0.0, 1.0), "c": (-1.0, 0.0)}
    catalog = {"first": "a", "second": "b", "third": "c"}
    expected = {"part1": "first", "part2": "second"}
    assert align("part1。part2", catalog, vectors) == expected
    assert align("part2。part1", dict(reversed(catalog.items())), vectors) == expected
    assert align("part1", catalog, vectors) == {}
    assert align("part1。part2", catalog, {k: (1.0, 0.0) for k in vectors}) == {}


def test_original_clauses_reach_receiver_without_action_keys_or_answer_fields():
    cases, spec = public(), fields()
    light = deepcopy(cases)
    for case in light:
        for name in ("target", "default", "initial", "actions", "far_actions"):
            case.pop(name)
        for item in case["probes"]:
            item.pop("gold")
    full = list(prompts("qwen", cases, spec))
    assert full == list(prompts("qwen", light, spec))
    assert len(full) == 1008
    assert len(list(prompts("strong", cases, spec))) == 720
    normal = [entry for entry in full if entry[0][1] < 4 and entry[1] == "D"]
    assert len(normal) == 288
    alternative = deepcopy(spec)
    for rule in alternative.values():
        rule["question"] = "hidden"
        for v in rule["values"].values():
            v["description"] += "annotation"
    assert normal == [
        entry for entry in prompts("qwen", light, alternative)
        if entry[0][1] < 4 and entry[1] == "D"
    ]


def test_deferred_and_wrong_advice_never_counts_as_success_or_an_empty_sample():
    data, spec = evidence(), fields()

    def choose(prompt, mapping):
        return {"letter": next(k for k, v in mapping.items() if v == "defer"),
                "elapsed_us": 40, "input_tokens": 50, "output_tokens": 1}

    sample = collect("gemma", data, spec, choose)
    observed = reconstruct(sample, data, spec)
    report = summarize(sample, data, spec)
    assert report["scores"]["D"]["deferred"] == 288
    assert report["scores"]["F"]["correct"] == 0
    assert report["stress_errors"]["D"]["all"] == 0
    assert report["alignment"]["D"]["wrong_clause"] == 0
    for name in ("D", "visible", "F"):
        assert len(observed.actions[name]) == 288
        assert set(observed.actions[name].values()) == {"defer"}
    for name in ("D", "F"):
        assert len(observed.stress[name]) == 216
        assert observed.cost[name]["input_tokens"] == 50 * 288
    with pytest.raises(ValueError):
        reconstruct({**sample, "rows": sample["rows"][1:]}, data, spec)
    sample["rows"][0]["letter"] = "D"
    with pytest.raises(ValueError):
        reconstruct(sample, data, spec)


def test_larger_recipient_stress_does_not_duplicate_the_registered_ordinary_fact_prompts():
    data, spec = evidence(), fields()

    def choose(prompt, mapping):
        return {"letter": "A", "elapsed_us": 1, "input_tokens": 70, "output_tokens": 1}

    sample = collect("strong", data, spec, choose)
    report = summarize(sample, data, spec)
    assert set(report["scores"]) == {"D", "visible"}
    assert report["scores"]["D"]["deferred"] >= 96
    assert report["stress_errors"]["F"]["all"] == 144
    assert report["stress_errors"]["D"]["contradictory"] == 48
    assert report["cost"]["F"] == {}
