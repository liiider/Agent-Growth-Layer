from scripts.value import revision_study as rev
from scripts.value.decisions import Row


def history():
    return [dict(id=f"past-{i}", role="direct", worker=f"w{i+1}", workflow="orders",
                 signs={"due": "lt" if i % 2 else "gt"},
                 winner="left" if i % 2 else "right") for i in range(4)]


def recipients() -> list[Row]:
    return [{"id": "noPair"}, {"id": "other", "workflow": "unknown", "role": "direct",
                               "signs": {"due": "lt"}}] + [
        dict(id=str(i), workflow="orders", role="linked", signs={"due": s})
        for i, s in enumerate(["lt", "lt", "gt", "eq"])
    ]


def test_audit_does_not_equate_stable_outputs_with_valid_versions():
    cases, _ = rev.run(history(), recipients(), "remove")
    assert cases["events"] == 4 and cases["full"] == 24 and cases["scoped"] == 16
    assert cases["previous"] == 12 and cases["changed"] == 0
    assert cases["op"] == cases["distinct"] == 0
    assert not cases["signal"]


def test_worker_exit_and_incoming_result_compare_exactly_to_full_history():
    source = history()[:3]
    cases, _ = rev.run(source, recipients(), "worker")
    assert cases["events"] == 3 and cases["withdrawn"] == cases["other_role"] == 9
    assert cases["op"] == 12 and cases["distinct"] == 9
    assert cases["unique"] == 3 and not cases["signal"]
    new, _ = rev.run(source[:2], recipients(), "add", source[2:])
    assert new["new"] == new["other_role"] == 3 and new["previous"] == 0
    assert new["changed"] == 3 and new["withdrawn"] == new["flipped"] == 0


def test_reclassify_verified_result_requires_unambiguous_evidence():
    rows = recipients()[2:]
    marks = {q["id"]: {"left": {"exact": i % 2 == 0}, "right": {"exact": i < 2}}
             for i, q in enumerate(rows)}
    assert [r["winner"] for r in rev.lessons(rows, marks)] == [
        "neither", "right", "left", "neither",
    ]
    assert rev.lessons([{"id": "absent"}], {}) == []
