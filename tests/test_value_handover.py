from copy import deepcopy

import pytest
from agent_growth import GrowthEngine

from scripts.value.decisions import public
from scripts.value.handover import exercise, verify
from scripts.value.strong import fields
from scripts.value.team import plan


def test_roles_can_reuse_correct_and_withdraw_without_changing_the_static_control(tmp_path):
    rule = public()[0]
    workflow = plan(rule["id"], rule["domain"], fields()[rule["id"]])
    engine = GrowthEngine(tmp_path / "shared.db")
    separate = GrowthEngine(tmp_path / "separate.db")
    row = exercise(workflow, engine, separate)
    totals = verify(workflow, row)
    assert totals["first"] == {"personal": 0, "latest": 2, "static": 4, "book": 4}
    assert totals["next"] == {"stale": 2, "updated": 4, "book": 4}
    assert totals["unwanted"] == 0 and totals["missing_or_unknown"] == 4
    assert totals["linked"] == 4
    assert totals["rejected"] == 4
    assert totals["audited"] == 8
    assert len(row["publications"]) == 2
    assert row["publications"][0]["revision"] != row["publications"][1]["revision"]
    for key in ["events", "publications", "rejected"]:
        missing = deepcopy(row)
        missing[key].pop()
        with pytest.raises(ValueError):
            verify(workflow, missing)
    broken = deepcopy(row)
    broken["events"][0]["action"] = "not_in_the_catalog"
    with pytest.raises(ValueError):
        verify(workflow, broken)
    changed = deepcopy(row)
    changed["publications"][1]["review_id"] = row["publications"][0]["review_id"]
    with pytest.raises(ValueError):
        verify(workflow, changed)


def test_workflow_derives_from_fact_descriptions_without_any_test_probe():
    for rule in public():
        record = fields()[rule["id"]]
        original = deepcopy(record)
        result = plan(rule["id"], rule["domain"], record)
        assert len(result.initial) == 2
        assert set(result.initial) == set(result.next_table)
        assert sum(result.initial[k] != result.next_table[k] for k in result.initial) == 1
        assert result.initial == {k: v["action"] for k, v in record["values"].items()}
        assert original == record
        with pytest.raises(ValueError):
            plan(rule["id"], rule["domain"], {"values": {}})
