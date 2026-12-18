import json
from io import StringIO

import pytest

from benchmark.protocol import hash_value
from scripts.value.answer_sources import select
from scripts.value.answers import record
from scripts.value.effect import grade, qualify, schedule, summary
from scripts.value.effect_study import OFFSET, cases


def test_third_sample_does_not_overlap_and_unequal_source_sizes_are_exact():
    keys = [str(i) for i in range(750)]
    first = select("2wikimultihopqa", keys, count=200)
    rest = select("2wikimultihopqa", keys, offset=200, count=400)
    assert len(rest) == 400 and not set(first).intersection(rest)
    with pytest.raises(ValueError):
        select("2wikimultihopqa", keys, count=0)
    with pytest.raises(ValueError):
        select("2wikimultihopqa", keys, count=True)


def test_exposure_coverage_requires_every_passage_and_no_prior_question():
    prior = [{"id": f"{i:04d}", "index": i} for i in range(OFFSET)]
    rows = [{"fold": 0, "needed": 2, "positions": {"fixed": [1, 5]}}] * (OFFSET + 1)
    amended = [{"visible": [1, 6], "n20": [2, 4]}] * (OFFSET + 1)
    item = {"id": "1000", "index": OFFSET}
    params = (1, prior, rows, [{"fixed": "fixed"}], amended)
    assert cases([item], *params) == [{"id": "1000", "S": True, "V": False, "M": True}]
    for bad in ({"id": "0001"}, {"index": 99}, {"index": -1}, {"index": OFFSET + 1}):
        with pytest.raises(ValueError):
            cases([{**item, **bad}], *params)


def test_omissions_require_an_answer_gain_and_must_also_beat_the_fixed_policy():
    a = {"M": {"em": 0.53, "f1": 0.58}, "V": {"em": 0.5, "f1": 0.55},
         "S": {"em": 0.51, "f1": 0.58}}
    assert qualify(a)
    for arm, metric, value in (("M", "em", 0.52), ("V", "f1", 0.59), ("S", "em", 0.54)):
        assert not qualify({**a, arm: {**a[arm], metric: value}})


def test_exposure_pairs_retain_broken_and_new_correct_answers_including_same_prompts():
    items = []
    for i in range(4):
        text = "A city?"
        shown = {"V": ["Nice"], "M": ["Paris"], "S": ["Paris"]}
        if i == 2:
            shown = {"V": ["Paris"], "M": ["Nice"], "S": ["Nice"]}
        items.append({"id": hash_value(i), "question": text, "passages": shown,
                      "clipped": {k: 0 for k in shown}})

    def reply(prompt):
        text = prompt[1]["content"].splitlines()[-1]
        return {"reply": text, "elapsed_us": 100, "input_tokens": 50, "output_tokens": 1,
                "finish": "stop"}

    trace = StringIO()
    record(schedule(items), reply, trace)
    calls = [json.loads(v) for v in trace.getvalue().splitlines()]
    keys = [x["id"] for x in items]
    refs = {k: ["Paris"] for k in keys}
    graded = grade(items, refs, calls)
    cases = [{"id": k, "S": True, "V": False, "M": True} for k in keys]
    result = summary(graded, cases)
    assert result["arms"]["M"]["exact"] == 3
    assert result["vs"]["V"]["gained"] == 3 and result["vs"]["V"]["lost"] == 1
    assert result["vs"]["S"]["same_input"] == 4
    assert result["signal"] and result["impact"]["V"]["double_harm"] == 1
    with pytest.raises(ValueError):
        summary(graded, cases[::-1])
    with pytest.raises(ValueError):
        grade(items, refs, calls[:-1])
