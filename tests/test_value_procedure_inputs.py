import pytest

from benchmark.protocol import canonical, hash_value
from scripts.value import procedure_inputs as frozen
from scripts.value.answers import render


def test_only_the_host_and_grading_step_need_titles():
    sample = {
        "id": hash_value("sample"),
        "question": "Who died earlier, Andrew or Claire?",
        "passages": {"S": [
            "Claire\nClaire (1900–1971) lived here.", "Andrew\nAndrew (1920–1972) did not.",
        ]},
    }
    batch, vault, measurement = frozen.prepare([sample], "S")
    assert measurement > 0 and len(batch) == 1
    item, = batch
    assert item["prompt"] == hash_value(render(sample, "S"))
    assert item["expert"] == "right" and item["role"] == "direct"
    assert vault[hash_value("sample")] == {"left": "Andrew", "right": "Claire"}
    assert "Andrew" not in canonical(item) and "winner" not in item
    frozen.validate(item, training=False)
    for mutation in ({"winner": "left"}, {"workflow": "bad"}, {"options": {}},
                     {"role": "other"}, {"signs": {"cost": "gt"}}, {"expert": "bad"}):
        with pytest.raises(ValueError):
            frozen.validate({**item, **mutation}, training=False)


def test_history_trace_explicitly_records_neither_or_a_verified_winner():
    sample = {"id": hash_value("example"), "question": "Who is older, Ann or Bee?",
              "passages": {"S": ["Ann\nAnn (born 1954).", "Bee\nBee (born 1977)."]}}
    for expected, label in (("left", "Ann"), ("neither", "Two"), ("right", "bee")):
        row = frozen.observe(sample, "w2", [label], {("bee",)})
        frozen.validate(row, training=True)
        assert row["overlap"] and row["winner"] == expected
        assert "expert" not in row and "options" not in row
    other = {**sample, "question": "Where do they live?"}
    skipped = frozen.observe(other, "w1", ["City"], {("notshown",)})
    frozen.validate(skipped, training=True)
    assert "winner" not in skipped and not skipped["overlap"]
    batch, vault, _ = frozen.prepare([other], "S")
    assert not vault and "workflow" not in batch[0]
    frozen.validate(batch[0], training=False)
