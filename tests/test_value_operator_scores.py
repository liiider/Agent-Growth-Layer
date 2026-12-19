import json

import httpx
import pytest

from scripts.value import operator_cache as cache
from scripts.value import operator_scores as calc
from scripts.value import operator_study as study
from scripts.value.decisions import Row, prompt_hash
from scripts.value.positive_study import marks


def example():
    return cache.Request("request", "Q", [{"role": "user", "content": "older"}])


def event():
    return {"call": 0, "kind": "Q", "key": "request", "letter": "B", "elapsed_us": 8,
            "input_tokens": 15, "output_tokens": 1, "prompt": prompt_hash(example().prompt)}


def test_fixed_single_letter_is_verified_before_billing():
    raw = event()
    assert calc.index([example()], [raw]) == {"request": raw}
    for edit in ({"key": "alternate"}, {"call": 2}, {"letter": "H"}, {"letter": "ABC"},
                 {"kind": "V"}, {"elapsed_us": 0}, {"output_tokens": 2}, {"prompt": "other"}):
        with pytest.raises(ValueError):
            calc.index([example()], [{**raw, **edit}])
    with pytest.raises(ValueError):
        calc.index([example()], [])


def test_cache_charges_interpretation_and_full_reader_only_if_needed():
    q = {"id": "task", "extract_us": 1, "times": {"N": 2}}
    grades = marks({"options": ["Blue", "Green"], "references": ["Green"]})
    fallback = {"side": "left", "input_tokens": 90, "model_us": 500, "search_us": 20,
                "output_tokens": 1}
    readers = {"F": {**fallback, "search_us": 0}, "M": fallback}
    invoice = {"side": "right", "paid": "request", "elapsed_us": 3}
    charges = {"request": event()}
    x = calc.bill(q, "X", invoice, readers, grades, charges)
    assert x["input_tokens"] == 15 and x["elapsed_us"] == 14 and x["exact"] and x["direct"]
    y = calc.bill(q, "X", {**invoice, "paid": None}, readers, grades, charges)
    assert y["input_tokens"] == 0 and y["elapsed_us"] == 6 and y["exact"]
    z = calc.bill(q, "X", {**invoice, "side": None}, readers, grades, charges)
    assert z["input_tokens"] == 105 and z["elapsed_us"] == 534
    assert not z["direct"] and z["output_tokens"] == 2 and not z["exact"]
    d = calc.bill(q, "D", {**invoice, "paid": "F", "side": "left"}, readers, grades, charges)
    assert d["elapsed_us"] == 506 and d["input_tokens"] == 90 and not d["exact"]


def test_generation_checks_schema_budget_and_paid_order():
    def serve(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert request.url.path == "/v1/chat/completions" and body["max_tokens"] == 1
        assert body["grammar"] == "root ::= [ABCDEFG]" and not body["cache_prompt"]
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "B"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 1},
        })

    with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(serve)) as client:
        result: Row = study.ask(client, example(), 0)
    assert result == {**event(), "elapsed_us": result["elapsed_us"]}


def test_whole_population_keeps_unmatched_questions_in_the_denominator():
    shared = {"q1": {"id": "q1", "exact": True, "input_tokens": 14},
              "q2": {"id": "q2", "exact": False, "input_tokens": 15}}
    chosen = {"q1": {"id": "q1", "exact": False, "input_tokens": 0}}
    assert calc.overlay(shared, chosen) == [chosen["q1"], shared["q2"]]
    assert shared["q1"]["exact"]
    with pytest.raises(ValueError):
        calc.overlay(shared, {"q1": shared["q2"]})
    with pytest.raises(ValueError):
        calc.overlay(shared, {"q3": {"id": "q3"}})
