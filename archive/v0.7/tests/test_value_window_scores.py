"""Separate added correctness from cheaper execution and enforce the process roster."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import window_scores as scores
from scripts.value.decisions import prompt_hash
from scripts.value.window_pack import WIRE
from scripts.value.window_run import validate


def answer(i, ok, spend=100):
    return {
        "id": str(i), "prediction": 1, "reference": 1, "overlap": int(ok),
        "exact": ok, "abstained": False, "elapsed_us": spend, "input_tokens": spend,
        "output_tokens": 1, "passages": 0, "finish": "stop",
        "prompt_sha256": hash_value([i, ok]), "answer_sha256": hash_value(ok),
    }


def test_more_correct_and_less_expensive_are_independent_claims():
    before = [answer(i, i >= 3) for i in range(20)]
    after = [answer(i, True, 110) for i in range(20)]
    delta = scores.compare(before, after, [0, 1, 2, 3, 4] * 4, 0, 20)
    assert delta["quality"] and not delta["passed"] and not delta["paid"]
    assert delta["same_input"] == 17 and delta["gained"] == 3 and not delta["lost"]
    cheaper = [answer(i, i >= 3, 50) for i in range(20)]
    delta = scores.compare(before, cheaper, [0, 1, 2, 3, 4] * 4, 0, 100)
    assert not delta["quality"] and delta["passed"] and not delta["paid"]


def test_each_arm_pays_only_for_what_it_loads_or_uses():
    q = {"id": "q", "extract_us": 7, "search_us": 13}
    old = {"left": {"exact": True}, "right": {"exact": False}}
    call = {"prompt": "p", "letter": "A", "elapsed_us": 21,
            "prep_us": 2, "input_tokens": 33, "output_tokens": 1}
    for k in "FHZGDMJ":
        item = scores.assess(q, k, old, call, 3)
        assert item["exact"] and item["elapsed_us"] == (46 if k in "MJ" else 33)
        assert item["input_tokens"] == 33 and item["model_us"] == 21


def test_prove_each_wire_digest_and_record_access_even_when_response_is_correct():
    blank = hash_value({})
    prompt = [{"role": "system", "content": "a"}, {"role": "user", "content": "b"}]
    locked = {"current": "hash", "writer": {"process": "source"},
              "rows": [{"id": "q", "prompts": {"F": prompt_hash(prompt)},
                        "bodies": {"F": hash_value({**WIRE, "messages": prompt})}}]}
    meta = {"current": "hash", "process": "new", "saved": blank, "lookup": blank,
            "total_us": 20, "boot_us": 4, "load_us": 3}
    calls = [{"id": "q", "prompt": prompt_hash(prompt), "letter": "B",
              "body": hash_value({**WIRE, "messages": prompt}), "input_tokens": 12,
              "output_tokens": 1, "prep_us": 2, "elapsed_us": 5}]
    validate(meta, calls, locked, "F")
    for changes in [{"process": "source"}, {"saved": "prior"}, {"total_us": 1}]:
        with pytest.raises(ValueError):
            validate({**meta, **changes}, calls, locked, "F")
    forged = deepcopy(calls)
    forged[0]["body"] = "altered"
    with pytest.raises(ValueError):
        validate(meta, forged, locked, "F")
