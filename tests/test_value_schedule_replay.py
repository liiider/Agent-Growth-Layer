import pytest

from scripts.value import schedule_replay as replay
from scripts.value.verify import Checks


def test_original_flow_runs_the_package_instead_of_merely_rechecking_experimental_scores():
    check = Checks()
    sample = replay.sample(check.read, -1)
    assert sample["60"]["right"] == 131 and sample["60"]["wrong"] == 0
    assert sample["60"]["cost"] == 284 and sample["60"]["count"] == 1000
    assert sample["30"]["right"] == 59 and sample["45"]["right"] == 94


def test_overlapping_implementation_checks_are_rejected():
    q = {"id": "abc", "workflow": "q", "signs": {"start": "lt"}, "role": "direct"}
    with pytest.raises(ValueError):
        replay.compare([q], [q], 5, {}, {}, ([], "joint", (0, ())))
