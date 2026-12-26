import copy

import pytest

from scripts.value.decisions import public
from scripts.value.strong import (
    ARMS,
    collect,
    evidence,
    fact_prompt,
    fields,
    replay,
)


def test_fact_prompt_excludes_action_menu_and_covers_each_position():
    specs = fields()
    case = public()[0]
    spec = specs[case["id"]]
    for order in ("012", "120", "201"):
        prompt, mapping = fact_prompt(case["initial"], spec, order)
        rendered = str(prompt)
        assert set(mapping) == set("ABC") and len(set(mapping.values())) == 3
        assert "defer" in mapping.values()
        assert case["initial"] in rendered and spec["question"] in rendered
        assert not any(s in rendered for s in case["actions"].values())
        assert case["correction"] not in rendered
        assert case["id"] not in rendered


def test_complete_public_replay_accepts_abstention_and_detects_swaps():
    source = evidence()
    spec = fields()

    def choose(prompt, codes):
        return {"letter": next((k for k, v in codes.items() if v == "defer"), "B"),
                "elapsed_us": 30, "input_tokens": 128, "output_tokens": 1}

    sample = collect(source, spec, choose)
    assert len(sample["rows"]) == 288 * len(ARMS)
    result = replay(sample, source, spec)
    assert result["F"]["correct"] == 0
    assert result["F"]["deferred"] == 288
    assert result["F"]["unanimous"] == 0
    assert result["F"]["both"] == 0
    assert result["E"]["correct"] == 96
    for key, val in (("input_tokens", 0), ("elapsed_us", True), ("letter", "AB")):
        bad = copy.deepcopy(sample)
        bad["rows"][2][key] = val
        with pytest.raises(ValueError):
            replay(bad, source, spec)
    bad = copy.deepcopy(sample)
    bad["rows"][0], bad["rows"][1] = bad["rows"][1], bad["rows"][0]
    with pytest.raises(ValueError):
        replay(bad, source, spec)
    with pytest.raises(ValueError):
        replay({**sample, "rows": sample["rows"][:-1]}, source, spec)
