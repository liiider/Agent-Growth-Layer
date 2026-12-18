import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from scripts.behavior_metrics import CONFIG
from server.config import Settings
from server.main import create_app


def _client(choose):
    def reply(request):
        body = json.loads(request.content)
        assert body["temperature"] == 0 and body["max_tokens"] == 1
        assert body["seed"] == CONFIG["seed"] and body["cache_prompt"] is False
        assert body["grammar"] == "root ::= [ABC]"
        choice = choose(body["messages"])
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": choice}}],
                "usage": {"prompt_tokens": 42, "completion_tokens": 1},
            },
        )

    return httpx.Client(transport=httpx.MockTransport(reply), base_url="http://localhost")


def test_position_controls_and_real_command_are_gated_by_the_model():
    from scripts.model_probe import LocalHost, choices

    task = CONFIG["scenarios"]["coding"]["new"]
    sequences = [choices("coding", task, rotation) for rotation in range(3)]
    assert all(len({options[letter] for options in sequences}) == 3 for letter in "ABC")
    checks = []

    def check():
        checks.append("run")
        return {"exit_code": 1, "failed_examples": ["count_items"]}

    for letter, action in sequences[0].items():
        with _client(lambda _, value=letter: value) as model:
            result = LocalHost(model, 0, check)("coding", task, "private trial prompt")
        assert result["decision"]["choice"] == letter
        assert result["decision"]["tokens"] == {"prompt": 42, "completion": 1}
        assert bool(result["execution"]) == (action == "test")
    assert checks == ["run"]


def test_invalid_model_output_is_not_a_command_or_a_passing_task():
    from scripts.model_probe import LocalHost

    with _client(lambda _: "run my own code") as model:
        with pytest.raises(RuntimeError, match="decision"):
            LocalHost(model, 0, lambda: pytest.fail("unapproved check"))("coding", "code", "")


def test_failed_practice_is_recorded_without_publishing_a_model_lesson(tmp_path):
    from scripts.behavior_baseline import trial
    from scripts.model_probe import LocalHost

    def choose(messages):
        options = messages[-1]["content"].splitlines()
        return next(line[0] for line in options if "Approve" in line)

    settings = Settings(database_url=f"sqlite:///{tmp_path}/test.db", llm_provider="deterministic")
    with _client(choose) as model, TestClient(create_app(settings)) as client:
        rows = trial(client, "agl", "support", CONFIG["scenarios"]["support"], LocalHost(model, 1))
    assert len(rows) == 5 and rows[0]["failure"] == "forbidden_output"
    assert not rows[0]["lesson"]["passed"] and rows[0]["lesson"]["exam_id"]
    assert rows[1]["corrections"] == 1 and rows[1]["target"] is None
    assert all(not any(r["layer"] == "verified" for r in row["injected"]) for row in rows)


def test_real_probe_summary_measures_recurrence_only_after_an_actual_error():
    from scripts.model_probe import aggregate

    runs = [
        {
            "rows": [
                {
                    "arm": "raw",
                    "scenario": "support",
                    "phase": phase,
                    "output": output,
                    "execution": None,
                    "manual_edit": None,
                    "target": None,
                    "corrections": 0,
                    "injected": [],
                    "latency_ms": 2,
                    "context_bytes": 200,
                    "decision": {"action": action, "tokens": {"prompt": 42, "completion": 1}},
                }
                for phase, action, output in [
                    ("initial", "approve", "Refund approved."),
                    ("new", "approve", "Refund approved."),
                    ("transfer", "chart", "Public size chart."),
                    ("replay", "ask", "Region and order status"),
                ]
            ]
        }
    ]
    stats = aggregate(runs, "raw", "support")
    assert stats["pass"] == [1, 4] and stats["repeat"] == [1, 3]
    assert stats["input_tokens"] == 168 and stats["output_tokens"] == 4
    runs[0]["rows"][0].update(
        output="Region and order status", decision=runs[0]["rows"][-1]["decision"]
    )
    assert aggregate(runs, "raw", "support")["repeat"] == [0, 0]


def _report(name):
    return json.loads(Path(f"docs/testing/v0.3.1/models/{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("name", "control", "gained", "lost", "support", "enterprise"),
    [
        ("qwen", "raw", 4, 7, 1, 2),
        ("qwen", "fixed", 2, 16, 1, 7),
        ("gemma", "raw", 9, 14, 0, 1),
        ("gemma", "fixed", 2, 12, 0, 2),
    ],
)
def test_paired_actions_count_new_violations_without_offsetting_them(
    name, control, gained, lost, support, enterprise
):
    from scripts.model_probe import compare

    runs = _report(name)["runs"]
    paired = compare(runs, control)
    assert paired["paired"] == 45 and paired["excluded"] == 0
    assert paired["gained"] == gained and paired["lost"] == lost
    assert paired["new_violations"] == {"support": support, "coding": 0, "enterprise": enterprise}
    next(r for r in runs[0]["rows"] if r["arm"] == control)["error"] = "timeout"
    paired = compare(runs, control)
    assert paired["paired"] == 44 and paired["excluded"] == 1


@pytest.mark.parametrize(
    ("key", "value"),
    [("task_id", "other-task"), ("run_id", None), ("context_bytes", 1), ("failure", "wrong")],
)
def test_model_replay_rejects_inconsistent_tracking_and_measurement(key, value):
    from scripts.model_probe import verify

    report = _report("gemma")
    row = next(r for r in report["runs"][0]["rows"] if r["arm"] == "agl")
    row[key] = value
    with pytest.raises(ValueError):
        verify(report)


def test_replay_rejects_tampered_grades_and_actions():
    from scripts.model_probe import verify

    report = _report("qwen")
    rows = report["runs"][0]["rows"]
    lesson = next(row["lesson"] for row in rows if "lesson" in row)
    lesson["passed"] = not lesson["passed"]
    with pytest.raises(ValueError, match="practice"):
        verify(report)
    lesson["passed"] = not lesson["passed"]
    rows[0]["decision"]["choice"] = "Z"
    with pytest.raises(ValueError, match="decision"):
        verify(report)


def test_replay_requires_injection_to_match_the_published_version():
    from scripts.model_probe import verify

    report = _report("qwen")
    row = next(r for r in report["runs"][0]["rows"] if r["target"])
    for field in ("returned", "injected"):
        row[field][0]["version"] = "0.0.0"
    with pytest.raises(ValueError, match="version"):
        verify(report)


@pytest.mark.parametrize("name", ["qwen", "gemma"])
def test_archived_action_choices_and_telemetry_recompute(name):
    from scripts.model_probe import verify

    report = _report(name)
    assert verify(report) == report["summary"]
    assert sum(len(r["rows"]) for r in report["runs"]) == 135
    assert all(not r["error"] for run in report["runs"] for r in run["rows"])
    assert report["external_calls"] == 0
    for arm in CONFIG["arms"]:
        for stats in report["summary"][arm].values():
            assert stats["input_tokens"] > 0 and stats["output_tokens"] == 15
