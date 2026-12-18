import json
from io import StringIO

import pytest

from benchmark.protocol import hash_value
from scripts.value import answers
from scripts.value.answer_sources import prompts_for
from scripts.value.local_answers import independently_grade, inspect_calls


def test_independent_grader_requires_token_order_and_counts_repetitions():
    assert independently_grade("An A．B, ７", ["the b seven", "B 7"]) == (2, 2, 2, True)
    assert independently_grade("north west", ["west north"]) == (2, 2, 2, False)
    assert independently_grade("May May 1", ["May 1"]) == (3, 2, 2, False)
    assert independently_grade("Unknown", ["UNKNOWN"]) == (0, 1, 0, False)


def test_local_source_recheck_rejects_answer_or_key_replacement():
    context = prompts_for("Planet?", ["Paris"], {arm: [0] for arm in "RSPT"})
    items = [{"id": hash_value(1), **context}]
    refs = {hash_value(1): ["Mars"]}
    target = StringIO()

    def serve(_):
        return {"reply": "MARS", "input_tokens": 42, "output_tokens": 2,
                "elapsed_us": 33, "finish": "stop"}

    answers.collect(items, serve, target)
    calls = [json.loads(r) for r in target.getvalue().splitlines()]
    archive = answers.grade(items, refs, calls)
    assert inspect_calls(answers.create(items), calls, archive, refs) == 5
    with pytest.raises(ValueError):
        inspect_calls(answers.create(items), calls, archive, {hash_value(1): ["Venus"]})
    calls[2]["reply"] = "Venus"
    with pytest.raises(ValueError):
        inspect_calls(answers.create(items), calls, archive, refs)
