import pytest

from scripts.value import schedule_replay as replay
from scripts.value.verify import Checks


def test_original_flow_runs_the_package_instead_of_merely_rechecking_experimental_scores():
    check = Checks()
    choices = {}
    sample = replay.sample(check.read, -1, capture=choices)
    assert set(choices) == {"30", "45", "60", "requires_sharing"}
    assert all(len(batch) == 1000 for batch in choices.values())
    assert any(choices["requires_sharing"].values())
    for key, answer in choices["requires_sharing"].items():
        assert answer is None or answer == choices["60"][key]
    assert sample["60"]["right"] == 131 and sample["60"]["wrong"] == 0
    assert sample["60"]["cost"] == 284 and sample["60"]["count"] == 1000
    assert sample["30"]["right"] == 59 and sample["45"]["right"] == 94


def test_subsequent_draws_cannot_be_substituted_in_the_model_pairing():
    with pytest.raises(ValueError, match="original"):
        replay.sample(Checks().read, 1, capture={})


def test_overlapping_implementation_checks_are_rejected():
    q = {"id": "abc", "workflow": "q", "signs": {"start": "lt"}, "role": "direct"}
    with pytest.raises(ValueError):
        replay.compare([q], [q], 5, {}, {}, ([], "joint", (0, ())))
