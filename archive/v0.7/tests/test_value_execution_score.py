import pytest

from scripts.value import execution_methods as methods
from scripts.value import execution_score as score
from scripts.value.decisions import prompt_hash


def _tasks():
    history = [({"start": "gt"}, "left"), ({"start": "lt"}, "right"),
               ({"start": "lt"}, "right")]
    return [methods.Question("q", {"start": "lt"}, history, "start", "max"),
            methods.Question("stop", {}, history, "start", "max")]


def _traces():
    output = []
    for i, (key, arm, reverse, prompt) in enumerate(methods.requests(_tasks())):
        letter = "A" if reverse else "B"
        if key == "stop" and arm == "R":
            letter = "C"
        output.append({"call": i, "prompt_sha256": prompt_hash(prompt), "letter": letter,
                       "elapsed_us": 22, "input_tokens": 5, "output_tokens": 1})
    return output


def test_model_requests_and_unsupported_cases_are_counted_separately():
    decisions, costs, stress = score.unpack(_tasks(), _traces(), {"q": "right", "stop": None})
    assert stress["R"]["unsafe"] == 0 and stress["F"]["unsafe"] == 1
    assert stress["F"]["both"] == 1 and stress["F"]["changed"] == 0
    assert all(v["q"] == "right" and not v["stop"] for v in decisions.values())
    assert "stop" not in costs["F"] and "q" in costs["F"]
    assert not costs["hybrid"]


def test_choice_costs_include_a_deferred_call_even_when_the_model_falls_back():
    records = [{**r, "letter": "C"} for r in _traces()]
    decisions, cost, _ = score.unpack(_tasks(), records, {"q": "right", "stop": None})
    assert decisions["F"]["q"] is None and cost["F"]["q"]["elapsed_us"] == 22
    bill = score.bill(cost["F"], {"q"})
    assert bill["elapsed_us"] == 22 and bill["input_tokens"] == 5 and bill["calls"] == 1
    assert score.bill(cost["F"], {"stop"})["calls"] == 0


@pytest.mark.parametrize("defect", [{"prompt_sha256": "changed"}, {"letter": "D"},
                                     {"call": 2}, {"output_tokens": 2}, {"elapsed_us": -1}])
def test_changed_control_records_are_rejected(defect):
    records = _traces()
    records[0].update(defect)
    with pytest.raises(ValueError):
        score.unpack(_tasks(), records, {"q": "right", "stop": None})


def test_quality_and_action_cost_gates_are_distinct():
    primary = {"correct": 123, "f1": .4, "gain": 30, "loss": 5}
    control = {**primary, "correct": 113}
    assert score.compare(primary, control, 0)["better"]
    assert not score.compare(primary, primary, 0)["better"]
    assert score.compare(primary, primary, 1)["saves"]
    assert not score.compare(primary, {**primary, "f1": .5}, 7)["saves"]
