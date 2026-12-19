import pytest

from scripts.value import qualification as trial
from scripts.value.decisions import Row


def test_each_role_receives_a_separate_missing_case_and_matching_history():
    rows: list[Row] = [
        {"id": f"r{i}", "role": "direct" if i < 2 else "linked",
         "workflow": "group", "signs": {"start": "lt" if i % 2 else "gt"}}
        for i in range(4)
    ]
    cases = [{"value": q["signs"]["start"], "evidence": q["id"],
              "expected": "left" if i % 2 else "right"} for i, q in enumerate(rows)]
    spec = {"roles": ["direct", "linked"], "field": "start",
            "tests": [*cases, {"value": None, "expected": None, "evidence": "blank"}]}
    rules = trial.per_role(rows, {"group": spec})
    tests = rules["group"]["tests"]
    assert len(tests) == len({t["evidence"] for t in tests}) == 6
    assert {t["role"] for t in tests if t["value"] is None} == {"direct", "linked"}
    assert len(spec["tests"]) == 5
    with pytest.raises(ValueError):
        trial.per_role(rows[:-1], {"group": spec})
    with pytest.raises(ValueError):
        trial.per_role([{**q, "role": "direct"} for q in rows], {"group": spec})


def test_queried_fields_cannot_be_substituted_or_inferred_from_inaccessible_facts():
    row = {"signs": {"start": "lt", "span": "gt"}}
    spec = {"field": "start", "code": "active_version"}
    assert trial.read_field(row, spec, "active_version", ("span",)) == {}
    assert trial.read_field(row, spec, "active_version", ("start",)) == {"active_version": "lt"}
    with pytest.raises(ValueError):
        trial.read_field(row, spec, "unknown_version", ("start",))
