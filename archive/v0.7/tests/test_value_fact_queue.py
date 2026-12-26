import pytest

from scripts.value import fact_queue as fq
from scripts.value.decisions import Row


def row(i, key, sign, winner) -> Row:
    return dict(id=str(i), workflow=key, role="direct", signs={"due": sign}, winner=winner)


def experiment():
    history = [row(str(i) + k, k, s, "left" if s == "lt" else "right")
               for k in ("ordinary", "repeated") for i, s in enumerate(("lt", "lt", "gt"))]
    revisions = [row(3, "ordinary", "gt", "left"), row(4, "repeated", "lt", "right")]
    tasks = [dict(id=str(i + 5), role="linked", workflow=k, signs={"due": "gt"})
             for i, k in enumerate(("ordinary", "repeated", "repeated", "repeated"))]
    return history, revisions, tasks


def test_priority_uses_only_observable_downstream_impact_and_preserves_verified_outcomes():
    history, revisions, queries = experiment()
    asked = []

    def verify(key):
        asked.append(key)
        return {"due": "gt"}

    rows, log = fq.review(history, revisions, queries, "impact", verify)
    assert asked == ["4", "3"] and [e["changes"] for e in log] == [3, 1]
    assert [r["winner"] for r in rows] == ["left", "right"]
    assert rows[1]["signs"] == {"due": "gt"} and revisions[1]["signs"] == {"due": "lt"}
    _, log = fq.review(history, revisions, queries, "prior", lambda _: {})
    assert [r["id"] for r in log] == ["3", "4"]
    assert all(not r["corrected"] for r in log)


def test_unknown_fields_and_consistent_history_do_not_manufacture_reviews():
    history, revisions, queries = experiment()
    consistent = [{**q, "winner": "right" if q["signs"]["due"] == "gt" else "left"}
                  for q in revisions]
    for name in ("impact", "prior", "online", "conflict"):
        _, log = fq.review(history, consistent, queries, name, lambda _: {})
        assert log == []
    with pytest.raises(ValueError):
        fq.review(history, revisions, queries, "impact", lambda _: {"new": "lt"})
    with pytest.raises(ValueError):
        fq.review(history, revisions, [{**queries[0], "winner": "left"}], "impact", lambda _: {})
    with pytest.raises(ValueError):
        fq.review(history, revisions * 2, queries, "impact", lambda _: {})
    with pytest.raises(ValueError):
        fq.review(history, revisions, queries, "missing", lambda _: {})
