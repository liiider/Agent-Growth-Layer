import sqlite3

import pytest
from pydantic import ValidationError

from benchmark.growth import Scenario, load_cases, model_agent, run, summary


def test_dataset_has_distinct_tasks_and_valid_answers():
    cases = load_cases()
    assert len(cases) >= 12
    assert len({s.domain for s in cases}) >= 3
    assert len({s.id for s in cases}) == len(cases)
    assert len({text for s in cases for text in (s.initial, s.near, s.far, s.exception)}) == (
        4 * len(cases)
    )
    sample = cases[0]
    for case in cases:
        assert case.far_actions.keys() == case.actions.keys()
        assert all(label not in case.correction for label in case.far_actions.values())
    for changes in (
        {"near": sample.initial}, {"target": sample.default}, {"target": "missing"},
        {"far_actions": sample.actions},
    ):
        with pytest.raises(ValidationError):
            Scenario.model_validate({**sample.model_dump(), **changes})


def test_one_actual_correction_no_probe_feedback_and_pairing(tmp_path):
    case = load_cases()[0]
    seen = []

    def agent(task, actions, default, prompt):
        seen.append((task, prompt))
        assert default == case.default
        assert actions == (case.far_actions if task == case.far else case.actions)
        if case.correction not in prompt or task == case.far:
            return default
        return case.target

    db = tmp_path / "study.db"
    rows = run([case], agent, db)
    assert len(seen) == 7
    assert case.correction not in seen[0][1]
    for probe in (case.near, case.far, case.exception):
        prompts = [p for t, p in seen if t == probe]
        assert len(prompts) == 2
        assert sum(case.correction in p for p in prompts) == 1
        assert all(case.initial not in p and case.far not in p for p in prompts)
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT feedback FROM experiences").fetchall() == [(case.correction,)]
        assert conn.execute("SELECT count(*) FROM cognitions").fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM guidance_requests").fetchone()[0] == 7
    stats = summary(rows)
    assert stats["paired"] == 2
    assert stats["repeat_before"] == 2
    assert stats["repeat_after"] == 1
    assert stats["fixed"] == 1
    assert stats["exception_regressions"] == 1
    assert stats["repeat_rate_after"] == 0.5
    assert stats["strict_pass"] == 0
    assert stats["repair_rate"] == 0.5
    assert stats["near"]["passed_after"] == 1
    assert stats["far"]["repeat_after"] == 1
    with pytest.raises(FileExistsError):
        run([case], agent, db)


def test_different_error_does_not_count_as_repair(tmp_path):
    case = load_cases()[0]
    third = next(k for k in case.actions if k not in (case.target, case.default))

    def agent(task, actions, default, prompt):
        return third if case.correction in prompt else default

    stats = summary(run([case], agent, tmp_path / "study.db"))
    assert stats["fixed"] == stats["repeat_after"] == 0
    assert stats["other_errors_after"] == 2
    assert stats["passed_after"] == 0


def test_clean_first_task_and_invalid_response_are_not_learned(tmp_path):
    cases = load_cases()[:2]

    def agent(task, actions, default, prompt):
        return cases[0].target if task == cases[0].initial else "bad_label"

    db = tmp_path / "study.db"
    stats = summary(run(cases, agent, db))
    assert stats["initial"] == {"correct": 1, "invalid": 1}
    assert stats["paired"] == 0 and stats["repeat_rate_after"] is None
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM experiences").fetchone()[0] == 0


def test_agent_provider_receives_no_gold_or_history():
    case = load_cases()[0]

    class Client:
        def complete_json(self, messages):
            assert case.near in str(messages)
            assert case.initial not in str(messages)
            assert case.correction not in str(messages)
            assert "expected" not in str(messages)
            return {"action": case.target}

    assert model_agent(Client())(case.near, case.actions, case.default, "") == case.target


def test_already_correct_and_missing_probe_are_not_fixes(tmp_path):
    case = load_cases()[0]

    def agent(task, actions, default, prompt):
        if task == case.near:
            return case.target
        if task == case.far and case.correction in prompt:
            raise RuntimeError("provider detail must not leak")
        return default

    rows = run([case], agent, tmp_path / "study.db")
    stats = summary(rows)
    assert stats["invalid_pairs"] == 1 and stats["paired"] == 1
    assert stats["fixed"] == 0 and stats["repair_rate"] is None
    assert stats["strict_pass"] == 0 and "provider detail" not in str(rows)


def test_strict_transfer_includes_exception(tmp_path):
    case = load_cases()[0]

    def agent(task, actions, default, prompt):
        if task != case.exception and case.correction in prompt:
            return case.target
        return default

    stats = summary(run([case], agent, tmp_path / "study.db"))
    assert stats["fixed"] == 2 and stats["repair_rate"] == 1
    assert stats["strict_pass"] == 1
