from copy import deepcopy

import pytest
from agent_growth import GrowthEngine

from benchmark.calibration import ORDERS
from scripts.value.decisions import public
from scripts.value.field_replay import exercise, verify
from scripts.value.strong import fields
from scripts.value.team import plan


def test_observations_go_through_the_published_book_before_scoring(tmp_path):
    case = public()[0]
    name = case["id"]
    flow = plan(name, case["domain"], fields()[name])
    states = ("defer", *flow.values)
    observed = {
        (name, i, order): states[j % 3] for i in range(4) for j, order in enumerate(ORDERS)
    }
    sample = exercise(flow, observed, GrowthEngine(tmp_path / "test.db"))
    actions = verify(flow, observed, sample)
    assert len(actions) == 24 and sum(p == "defer" for p in actions.values()) == 8
    assert set(actions.values()) == set(flow.initial.values()) | {"defer"}
    for key, bad in (("role", "guest"), ("action", "fake"), ("revision", "unpublished")):
        corrupted = deepcopy(sample)
        corrupted["receipts"][0][key] = bad
        with pytest.raises(ValueError):
            verify(flow, observed, corrupted)
    corrupted = deepcopy(sample)
    corrupted["receipts"].reverse()
    with pytest.raises(ValueError):
        verify(flow, observed, corrupted)
    with pytest.raises(ValueError):
        verify(flow, {k: "defer" for k in observed}, sample)
