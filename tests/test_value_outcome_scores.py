from scripts.value import outcome_scores as report
from scripts.value.decisions import Row, hash_value


def test_a_single_counterexample_halts_the_step_and_returns_the_entire_fallback_set():
    def sample(i) -> Row:
        return {"id": hash_value(i), "role": "direct", "goal": ["earlier"], "n": 2,
                "nav": "self", "options": {"self.min_start": "a", "self.max_start": "b"},
                "verified": "a", "expert": "self.min_start", "worker": "w1"}

    taught = [sample(i) for i in (1, 2, 3)]
    taught[2]["verified"] = "b"
    query = {k: v for k, v in sample(9).items() if k not in {"worker", "verified"}}
    calls = [{"id": query["id"], "exact": False}]
    grades = {query["id"]: {"self.min_start": {"exact": True}, "self.max_start": {"exact": False}}}
    states = report.trajectory(taught, [query], calls, grades)
    assert states["changes"] == [[2, 1, 1, 0, 1, 0], [3, 0, 0, 0, 0, 1]]
    assert states["drops"] == 1 and states["improvements"] == 1


def test_claims_are_relative_to_full_teaching_and_require_improvement_over_both_baselines():
    model = {"correct": 100, "replaced_wrong": 13}
    chosen = {"correct": 90, "f1": 0.9, "replaced_wrong": 6}
    assert report.efficient(50, model, chosen)
    assert not report.efficient(50, model, {**chosen, "correct": 89})
    assert not report.efficient(50, model, {**chosen, "replaced_wrong": 7})
    win = {"correct": 82, "f1": 0.9, "replaced_wrong": 8}
    assert report.wins(400, chosen, win)
    assert not report.wins(400, chosen, {**win, "f1": 0.91})
    assert not report.wins(400, chosen, {**win, "correct": 83})
    assert not report.wins(400, chosen, {**win, "replaced_wrong": 5})
