from scripts.value import learning_curve as curve
from scripts.value.verify import Checks


def test_input_order_is_preserved_and_revisions_include_deferrals():
    before = {"correct": 5, "n": 20, "f1": 0.7, "replaced_wrong": 1, "input_saved": 300}
    end = dict(before, correct=7)
    scores = {"initial": before, "end": end, "own": before, "expert": end}
    assert curve.gates(scores, {"gain": 3, "loss": 1}) == {
        "growth": True, "cross": True, "expert": True,
    }
    assert not curve.gates(scores, {"gain": 3, "loss": 2})["growth"]
    scores["end"] = dict(end, replaced_wrong=2)
    assert not curve.gates(scores, {"gain": 3, "loss": 1})["growth"]
    scores["end"] = dict(end, f1=0.6)
    assert not any(curve.gates(scores, {"gain": 3, "loss": 1}).values())


def test_unseen_worker_is_measured_after_departure_without_losing_any_intact_history():
    jobs = [{"id": "q", "role": "linked", "workflow": "amount", "signs": {"due": "lt"}}]
    rows = [dict(id=f"history{i}", worker=f"w{i+1}", role="direct", workflow="amount",
                 signs={"due": "lt" if i else "gt"}, winner="left" if i else "right")
            for i in range(3)]
    extra = [dict(id="new", role="direct", workflow="amount", signs={"due": "gt"},
                  winner="neither")]
    result = curve.controls(rows, extra, jobs)
    assert result["own"] == ["left"] and result["expert"] == [None]
    assert all(result[f"without_w{i}"] == [None] for i in range(1, 5))
    assert curve.controls(rows, [], jobs)["without_w4"] == ["left"]
    assert curve.controls(rows, [], jobs)["without_w1"] == [None]


def test_original_plan_and_every_change_are_pinned_without_reading_the_model():
    archive = Checks()
    for suffix, count in [("", 141), ("_m", 142)]:
        plan = curve.predict(archive.read("procedures"), archive.read("procedure-scores"),
                             archive.read("incremental"), suffix)
        assert plan["added"] == count and len(plan["steps"][str(count)]) == 200
