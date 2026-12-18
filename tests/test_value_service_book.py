"""Real SDK exercises use only synthetic local identities."""

from copy import deepcopy

import pytest

from benchmark.protocol import hash_value
from scripts.value import service_book as books
from scripts.value.decisions import Row

WORKFLOW = hash_value("compare")
PLAN = {"operations": [{"field": "start", "direction": "min"}],
        "history_sha256": hash_value("history"), "support": 3}
HISTORY = [
    {"workflow": WORKFLOW, "id": hash_value(i), "worker": "w" + str(i + 1),
     "signs": {"start": sign}, "winner": choice}
    for i, (sign, choice) in enumerate((("lt", "left"), ("gt", "right"), ("lt", "left")))
]
EXAM: list[Row] = [
    {"id": hash_value(i + 10), "role": role, "workflow": WORKFLOW, "signs": {"start": sign}}
    for i, (role, sign) in enumerate((("linked", "gt"), ("direct", "lt"), ("direct", "gt")))
]
MARKS = {r["id"]: {"left": {"exact": r["signs"]["start"] == "lt"},
                   "right": {"exact": r["signs"]["start"] == "gt"}} for r in EXAM}


def definition():
    return books.design({WORKFLOW: PLAN}, HISTORY, EXAM, MARKS)[WORKFLOW]


def test_require_an_unambiguous_field_and_contrasts_in_the_receiving_role():
    roster = definition()
    assert roster["roles"] == ["direct"]
    assert len(roster["evidence"]) == 3 and len(roster["tests"]) == 3
    grades = deepcopy(MARKS)
    grades[EXAM[1]["id"]]["left"]["exact"] = False
    assert not books.design({WORKFLOW: PLAN}, HISTORY, EXAM, grades)
    for changes in ([], PLAN["operations"] * 2):
        assert not books.design({WORKFLOW: {**PLAN, "operations": changes}}, HISTORY, EXAM, MARKS)
    with pytest.raises(ValueError, match="Reused"):
        books.design({WORKFLOW: PLAN}, HISTORY, HISTORY, MARKS)
    with pytest.raises(ValueError, match="counterexample"):
        books.design({WORKFLOW: PLAN}, [{**HISTORY[0], "winner": "right"}], EXAM, MARKS)


def test_eligibility_at_the_time_of_use_and_trace_after_source_withdrawal(tmp_path):
    roster = definition()
    arrival = books.publish(tmp_path / "sim.db", WORKFLOW, roster)
    assert arrival.suggest("new", "direct", {"start": "lt"}).action == "left"
    assert arrival.suggest("other", "linked", {"start": "lt"}).action is None
    assert arrival.suggest("tied", "direct", {"start": "eq"}).action is None
    assert arrival.suggest("missing", "direct", {}).action is None
    assert arrival.suggest("late", "direct", {"start": "gt"}).action == "right"
    end = books.retire(arrival)
    assert end["withdrawn"] and end["blocked"]
    assert set(end["suggested"]) == {"new", "late"}
    assert set(end["unknown"]) == {"tied", "missing"}
    assert set(end["guards"]) == {"before", "denied", "high", "absent"}
    assert arrival.suggest("later", "direct", {"start": "gt"}).action is None
