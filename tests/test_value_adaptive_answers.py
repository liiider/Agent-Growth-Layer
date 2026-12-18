import json
from io import StringIO

import pytest

from benchmark.protocol import hash_value
from scripts.value.adaptive_answers import collect, grade, measure, schedule
from scripts.value.answer_sources import prompts_for


def test_future_answers_use_only_the_frozen_prefixes_and_retain_fallbacks():
    context = prompts_for(
        "Which city?", ["Paris", "Nice", "Cannes", "Lille", "Tours"],
        {"R": [4, 1, 2, 0, 3], "S": [1, 2, 3, 0, 4],
         "P": [4, 3, 0, 2, 1], "T": [0, 2, 1, 4, 3]},
    )
    items = [{"id": hash_value(i), **context} for i in range(2)]
    refs = {x["id"]: ["Paris"] for x in items}
    controls = {
        "preserved": {"B": True, "H": True},
        "sample": [{"team": True, "B": 5, "H": 3, "D": 2, "L": 2, "I": 2},
                   {"team": False, "B": 5, "H": 5, "D": 5, "L": 5, "I": 5}],
    }
    prompts = dict(schedule(items, controls))
    assert len(prompts) == 10
    assert prompts[hash_value(0), "D"][1]["content"].endswith("Paris\n\nCannes")
    assert prompts[hash_value(0), "L"][1]["content"].endswith("Nice\n\nCannes")
    assert prompts[hash_value(1), "D"] == prompts[hash_value(1), "B"]

    def reply(messages):
        answer = "Paris" if "Paris" in str(messages) else "UNKNOWN"
        return {"reply": answer, "input_tokens": len(str(messages)), "output_tokens": 2,
                "elapsed_us": 100, "finish": "stop"}

    target = StringIO()
    collect(items, controls, reply, target)
    calls = [json.loads(r) for r in target.getvalue().splitlines()]
    records = grade(items, controls, refs, calls)
    result = measure(records, [r["id"] for r in items], controls)
    assert result["arms"]["D"]["em"] == 1
    assert result["arms"]["H"]["em"] == 0.5
    assert result["vs"]["B"]["same_input"] == 1
    assert result["vs"]["L"]["gained"] == 1
    assert not result["savings"]["B"]
    with pytest.raises(ValueError):
        grade(items, controls, refs, calls[:-1])
    with pytest.raises(ValueError):
        measure(records[::-1], [x["id"] for x in items], controls)
    next(r for r in records if r["arm"] == "D")["passages"] = 4
    with pytest.raises(ValueError):
        measure(records, [x["id"] for x in items], controls)
