import json
from copy import deepcopy
from io import StringIO

import httpx
import pytest

from benchmark.protocol import hash_value
from scripts.value.answer_scoring import evaluate, qualify, scores, tokenize
from scripts.value.answer_sources import ARM_ORDER, prompts_for
from scripts.value.answers import collect, complete, create, grade


def sample(label: int):
    ranked = {arm: [0] for arm in ARM_ORDER[1:]}
    base = prompts_for("Which planet?", ["It is Jupiter."], ranked)
    return {"id": hash_value(label), **base}


def fixed(messages):
    assert "gold" not in str(messages) and "ARSPT" not in str(messages)
    return {"reply": "Jupiter", "input_tokens": 32, "output_tokens": 1,
            "finish": "stop", "elapsed_us": 10}


def test_visible_answer_is_scored_ordered_with_unicode_aliases_and_repeated_tokens():
    assert tokenize("The Årea, an A. ３-4") == ("årea", "3", "4")
    exact = evaluate("an EAST park.", ["park east", "East Park"])
    assert exact["exact"] and exact["overlap"] == exact["reference"] == 2
    wrong = evaluate("one day", ["day one"])
    assert wrong["overlap"] == 2 and not wrong["exact"]
    partially = evaluate("red red red", ["red blue red", "blue", "day"])
    assert partially["prediction"] == 3 and partially["overlap"] == 2
    for text in ("UNKNOWN.", "", "the!"):
        mark = evaluate(text, ["unknown"])
        assert mark["abstained"] and not mark["exact"] and mark["overlap"] == 0


def test_no_answers_groups_or_identifiers_reach_model_and_no_prompt_caching():
    prompts = list(create([sample(0)]))
    assert len(prompts) == 5 and set(k[1] for k, _ in prompts) == set(ARM_ORDER)
    rendered = {key[1]: messages for key, messages in prompts}
    assert rendered["P"] == rendered["T"] == rendered["R"] == rendered["S"]
    assert "Jupiter" not in str(rendered["A"])
    assert all("Which planet?" in str(v) and hash_value(0) not in str(v)
               for v in rendered.values())

    def serve(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["temperature"] == 0 and body["seed"] == 42
        assert body["max_tokens"] == 32 and body["cache_prompt"] is False
        assert "grammar" not in body and req.url.path == "/v1/chat/completions"
        return httpx.Response(200, json={
            "choices": [{"message": {"content": "Jupiter"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 101, "completion_tokens": 32},
        })

    with httpx.Client(base_url="http://127.0.0.1", transport=httpx.MockTransport(serve)) as client:
        observation = complete(client, rendered["R"])
        assert observation["finish"] == "length" and observation["reply"] == "Jupiter"
        assert observation["output_tokens"] == 32


def test_every_call_is_paired_and_count_replay_cannot_accept_forged_measurements():
    items = [sample(i) for i in range(4)]
    refs = {row["id"]: ["Jupiter"] for row in items}
    f = StringIO()
    collect(items, fixed, f)
    data = [json.loads(line) for line in f.getvalue().splitlines()]
    assert len(data) == 20
    for item in data:
        if item["arm"] == "T" and item["id"] == hash_value(1):
            item["reply"] = "UNKNOWN"
        if item["arm"] == "S" and item["id"] == hash_value(3):
            item["reply"] = "The red Jupiter"
    graded = grade(items, refs, data)
    assert "Jupiter" not in json.dumps(graded) and "Which planet" not in json.dumps(graded)
    record = scores(graded, [item["id"] for item in items])
    assert record["arms"]["T"]["em"] == 0.75
    assert record["arms"]["S"]["f1"] == pytest.approx((3 + 2 / 3) / 4)
    assert record["arms"]["T"]["abstained"] == 1
    assert record["vs"]["S"]["gained"] == record["vs"]["S"]["lost"] == 1
    assert record["arms"]["A"]["passages"] == 0
    assert not record["strong"]
    with pytest.raises(ValueError):
        grade(items, refs, data[:-1])
    with pytest.raises(ValueError):
        grade(items, refs, data[::-1])
    with pytest.raises(ValueError):
        scores(graded[:-1], [item["id"] for item in items])
    for field, value in (("overlap", 9), ("finish", "error"), ("elapsed_us", 0),
                         ("answer_sha256", "not-a-hash"), ("input_tokens", True)):
        modified = deepcopy(graded)
        modified[0][field] = value
        with pytest.raises(ValueError):
            scores(modified, [item["id"] for item in items])


def test_predeclared_thresholds_include_harms_and_the_personal_comparison():
    arms = {key: {"em": value, "f1": 0.7} for key, value in
            zip(ARM_ORDER, [0.0, 0.5, 0.55, 0.58, 0.60], strict=True)}
    assert qualify(arms)
    for key, field, value in (("T", "f1", 0.699), ("P", "em", 0.581),
                              ("S", "em", 0.551), ("R", "em", 0.501)):
        other = deepcopy(arms)
        other[key][field] = value
        assert not qualify(other)
