import json
from io import StringIO

import pytest

from benchmark.protocol import hash_value
from scripts.value import answers, execution
from scripts.value.decisions import Row


def test_original_five_passages_and_question_hash_are_required():
    item = {"id": "job", "question": "When?", "passages": {"S": list("abcde")}}
    task = {"id": "job", "prompt": hash_value(answers.render(item, "S"))}
    execution.check_items([item], [task])
    with pytest.raises(ValueError):
        execution.check_items([{**item, "question": "Different?"}], [task])
    with pytest.raises(ValueError):
        execution.check_items([{**item, "passages": {"S": list("abcd")}}], [task])
    with pytest.raises(ValueError):
        execution.check_items([item], [task, task])


def test_answer_journal_is_regraded_independently_and_removes_the_answer_text():
    def generate(prompt):
        return {"reply": "March", "input_tokens": 20, "output_tokens": 2, "elapsed_us": 300,
                "finish": "stop"}

    group: list[Row] = [{"id": "target", "question": "When?", "passages": {"S": list("abcde")}}]
    stream = StringIO()
    answers.record(execution.baseline(group), generate, stream)
    output = json.loads(stream.getvalue())
    grades = execution.grade(group, {"target": ["March"]}, [output])
    assert grades[0]["exact"] and "reply" not in grades[0]
    with pytest.raises(ValueError):
        execution.grade(group, {}, [output])
    with pytest.raises(ValueError):
        execution.grade(group, {"target": ["March"]}, [{**output, "arm": "V"}])
