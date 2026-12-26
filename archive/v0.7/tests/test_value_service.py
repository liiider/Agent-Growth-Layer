import io
import json
from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import answers, service
from scripts.value import service_scoring as score
from scripts.value.compare_passages import extract
from scripts.value.decisions import Row


def example():
    q = "Who is older, Ann or Bee?"
    texts = ["Ann\nAnn (born 1991).", "Bee\nBee (born 1993)."]
    info = extract(q, texts)
    assert info
    job: Row = {"id": hash_value(q), "question": q, "passages": {"V": texts}}
    return info, job


def fake_model(prompt):
    assert prompt[1]["content"].startswith("Question")
    return {"reply": "Bee", "input_tokens": 100, "output_tokens": 1, "finish": "stop",
            "elapsed_us": 1}


def test_each_fallback_is_rerun_and_each_expert_match_avoids_a_call():
    _, job = example()
    log = io.StringIO()
    service.record([job], {}, fake_model, log)
    requests = [json.loads(x) for x in log.getvalue().splitlines()]
    assert [r["arm"] for r in requests] == service.order(job["id"])
    prompt = hash_value(answers.render(job, "V"))
    for call in requests:
        assert call["prompt_sha256"] == prompt
        assert call["elapsed_us"] >= call["model_us"]
        if call["arm"] == "E":
            assert call["side"] == "left" and call["reply"] == "Ann"
            assert not call["input_tokens"] and not call["model_us"]
        else:
            assert call["side"] is None and call["reply"] == "Bee"
            assert call["input_tokens"] == 100
    marks = service.grade([job], {job["id"]: ["Ann"]}, requests)
    assert "reply" not in str(marks)
    assert sum(m["exact"] for m in marks) == 1
    damaged = deepcopy(requests)
    damaged[0]["prompt_sha256"] = hash_value("wrong")
    with pytest.raises(ValueError):
        service.grade([job], {job["id"]: ["Ann"]}, damaged)


def test_untouched_model_calls_and_real_substitutions_are_counted_separately():
    _, job = example()
    log = io.StringIO()
    service.record([job], {}, fake_model, log)
    raw = [json.loads(x) for x in log.getvalue().splitlines()]
    marks = service.grade([job], {job["id"]: ["Ann"]}, raw)
    groups = {m["arm"]: [m] for m in marks}
    groups["B"][0]["elapsed_us"] = 400
    groups["E"][0]["elapsed_us"] = 200
    steps = score.compare(groups["B"], groups["E"])
    assert steps["gained"] == 1 and steps["lost"] == 0 and steps["faster"] and steps["double"]
    assert steps["shared_fallback"] == steps["unstable"] == 0
    same = score.compare(groups["B"], groups["G"])
    assert same["shared_fallback"] == 1 and not same["unstable"] and not same["faster"]
    groups["G"][0]["answer_sha256"] = hash_value("something")
    assert score.compare(groups["B"], groups["G"])["unstable"] == 1
    groups["B"][0]["elapsed_us"] = 500
    groups["E"][0]["elapsed_us"] = 300
    assert not score.compare(groups["B"], groups["E"])["double"]
    assert not score.compare(groups["E"], groups["B"])["faster"]
