from copy import deepcopy

import pytest
from agent_growth import GrowthEngine

from scripts.value.contributors import exercise, verify
from scripts.value.decisions import public
from scripts.value.strong import fields
from scripts.value.team import plan


def test_late_counterexample_cannot_be_outvoted_by_a_duplicate_or_other_roles(tmp_path):
    record = public()[0]
    name = record["id"]
    work = plan(name, record["domain"], fields()[name])
    result = exercise(work, GrowthEngine(tmp_path / "example.db"))
    counts = verify(work, result)
    assert counts["reports"] == 4 and counts["unique_jobs"] == 3
    assert counts["preserved"] == 1 and counts["corrected"] == 1
    assert counts["conflicts_blocked"] == 1 and counts["unexpected"] == 0
    for key, value in [("after", result["before"]), ("blocked", False),
                       ("withdrawn", False), ("corrected_runs", ["first"])]:
        wrong = deepcopy(result)
        wrong[key] = value
        with pytest.raises(ValueError):
            verify(work, wrong)
