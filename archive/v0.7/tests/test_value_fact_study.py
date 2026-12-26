import pytest

from scripts.value import fact_queue
from scripts.value import fact_study as study


def test_repairs_never_extend_permissions_or_mutate_the_original_signs():
    item = {"id": "a", "workflow": "job", "role": "direct", "winner": "left",
            "signs": {"start": "lt"}}
    fixed = {"a": {"repair": {"signs": {"start": "gt"}, "expert": "right"}}}
    new, = study.adapt([item], fixed, "repair")
    assert new["signs"] == {"start": "gt"} and new["winner"] == "left"
    assert not new.get("expert") and item["signs"] == {"start": "lt"}
    with pytest.raises(ValueError):
        study.adapt([item], {"b": fixed["a"]}, "repair")


def test_related_procedures_do_not_read_any_later_task_evidence():
    base = [dict(id=str(i), workflow="test", signs={"start": "lt" if i else "gt"},
                 winner="left" if i else "right", role="direct") for i in range(3)]
    extra = [{**base[1], "id": "3", "winner": "right"}]
    queries = [dict(id="4", workflow="test", signs={"start": "gt"}, role="linked", expert=None)]
    sample = {"checks": {"3": {"start": "gt"}}, "first": {}, "second": {}}
    result = study.choices(base, extra, queries, {}, sample)
    assert result["choices"]["none"] == [None]
    for key in fact_queue.METHODS:
        if key != "none":
            assert result["choices"][key] == ["right"]
    sample["checks"]["4"] = {"start": "lt"}
    with pytest.raises(ValueError):
        study.choices(base, extra, queries, {}, sample)
