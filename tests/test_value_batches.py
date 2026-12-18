from copy import deepcopy

import pytest
from agent_growth import GrowthEngine

from scripts.value.batches import ARMS, exercise, verify
from scripts.value.decisions import public
from scripts.value.strong import fields
from scripts.value.team import plan


def test_batched_and_individual_costs_require_the_same_decisions_and_receipts(tmp_path):
    case = public()[0]
    name = case["id"]
    flow = plan(name, case["domain"], fields()[name])
    trial = exercise(flow, GrowthEngine(tmp_path / "batch.db"), rounds=1)
    times = verify(flow, trial, rounds=1)
    assert times.keys() == set(ARMS)
    assert all(value > 0 for value in times.values())
    assert len(trial["samples"]) == len(ARMS)
    assert all(row["audited"] == 16 for row in trial["samples"])
    for field, bad in [("audited", 15), ("us", 0), ("actions", [None] * 16)]:
        changed = deepcopy(trial)
        changed["samples"][0][field] = bad
        with pytest.raises(ValueError):
            verify(flow, changed, rounds=1)
    with pytest.raises(ValueError):
        verify(flow, trial, rounds=2)
