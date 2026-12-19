import pytest

from scripts.value import step_inputs as inputs
from scripts.value.answer_scoring import tokenize
from scripts.value.decisions import hash_value


def test_public_choices_avoid_text_and_ignore_injected_reference_fields():
    example = {
        "id": "a" * 64,
        "question": "Who was born earlier, May or Fei?",
        "passages": {"S": ["May\nMay (born 2 June 1980)", "Fei\nFei (born 20 June 1970)"]},
    }
    data, local = inputs.prepare(example, "S")
    assert inputs.prepare({**example, "answer": "Changed", "type": "fake"}, "S") == (data, local)
    assert "May" not in str(data) and "Fei" not in str(data)
    assert local["self.min_start"] == "Fei"
    assert data["options"]["self.min_start"] == hash_value(tokenize("Fei"))
    inputs.validate(data, training=False)
    for edit in ({"teaching": "self.max_start"}, {"goal": ["date"]}, {"n": 5},
                 {"prompt": "raw"}, {"options": {"broken": "answer"}}):
        with pytest.raises(ValueError):
            inputs.validate({**data, **edit}, training=False)


def test_model_and_historical_read_errors_stay_out_of_the_recipient_features():
    record = {
        "_id": "opaque", "question": "Who was born earlier, May or Fei?",
        "context": [["May", ["May (born 1980)"]], ["Fei", ["Born 1950."]]],
        "answer": "Fei", "evidences": [["May", "date of birth", "1980"],
                                        ["Fei", "date of birth", "1950"]],
    }
    history = inputs.observation(record, "w1")
    assert history["teaching"] == "self.min_start" and history["read"] == "missing"
    inputs.validate(history, training=True)
    with pytest.raises(ValueError):
        inputs.validate(history, training=False)
    broken = {**record, "context": [["May", ["May (born 1980)"]], ["Fei", ["Fei (born 1990)"]]]}
    assert inputs.observation(broken, "w1")["read"] == "incorrect"
