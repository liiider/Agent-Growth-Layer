import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from benchmark.growth import load_cases
from benchmark.local_models import ChoiceModel
from benchmark.transfer import compare, experiment, render_question, validate_models


class Recorder:
    def __init__(self, choice: str):
        self.choice = choice
        self.calls: list[list[dict[str, str]]] = []

    def __call__(self, messages, codes):
        self.calls.append(messages)
        return self.choice


class Memory:
    def __init__(self):
        self.writes = []

    def add(self, scope, correction):
        self.writes.append((scope, correction))

    def search(self, scope, question):
        assert self.writes[0][0] == scope
        return self.writes[0][1]


def test_transfer_exposes_history_only_to_history_arm(tmp_path: Path):
    case = load_cases()[0]
    source = Recorder(case.default)
    target = Recorder(case.target)
    memory = Memory()
    result = experiment([case], source, target, tmp_path / "a.db", memory)
    assert len(source.calls) == 1 and case.correction not in str(source.calls)
    assert len(memory.writes) == 1 and len(target.calls) == 21
    assert result[0]["status"] == "corrected"
    for probe in result[0]["probes"]:
        assert set(probe["arms"]) == set("ABCDEFS")
        assert probe["candidate_returned"] and probe["memory_hit"]
        assert probe["arms"]["C"]["prompt_sha256"] == probe["arms"]["D"]["prompt_sha256"]
        full = target.calls[probe["arms"]["E"]["call"]][0]["content"]
        combined = target.calls[probe["arms"]["F"]["call"]][0]["content"]
        assert combined == full + "\n" + case.correction
        assert result[0]["experience_id"] not in full
        inputs = set()
        for arm, item in probe["arms"].items():
            messages = target.calls[item["call"]]
            assert (case.initial in str(messages)) == (arm == "B")
            assert (case.correction in str(messages)) == (arm not in "AS")
            assert ("Runtime Guidance" in str(messages)) == (arm in "EFS")
            assert len(messages) == (4 if arm == "B" else 2)
            inputs.add(messages[-1]["content"].split("任务：")[-1])
        assert len(inputs) == 1
    assert compare(result, "A", "E")["transfer"]["delta_pp"] == 0


def test_no_mistake_no_training_or_receiver_call(tmp_path: Path):
    case = load_cases()[0]
    target = Recorder(case.target)
    result = experiment([case], Recorder(case.target), target, tmp_path / "b.db")
    assert not target.calls and result[0]["status"] == "correct"
    assert compare(result, "A", "E")["transfer"]["delta_pp"] is None


def test_paired_lift_and_abstentions(tmp_path: Path):
    case = load_cases()[0]
    result = experiment([case], Recorder(case.default), Recorder(case.default), tmp_path / "a.db")
    probes = result[0]["probes"]
    for probe in probes:
        probe["arms"]["E"]["action"] = case.target
    probes[1]["arms"]["E"]["action"] = None
    diff = compare(result, "A", "E")
    assert diff["transfer"]["delta_pp"] == 100
    assert diff["transfer"]["paired"] == 1
    assert diff["transfer"]["missing"] == 1
    assert diff["exception"]["losses"] == 1
    assert diff["exception"]["delta_pp"] == -100
    assert compare(result, "D", "F")["transfer"]["paired"] == 0


def test_model_and_question_isolation():
    case = load_cases()[0]
    for kind in ("initial", "near", "far", "exception"):
        task, codes = render_question(case, kind)
        assert set(codes.values()) == set(case.actions)
        assert case.correction not in task
        assert getattr(case, kind) in task
        assert case.target not in task
    with pytest.raises(ValueError):
        validate_models("identical", "identical")


def test_rotation_balances_every_label_and_updates_the_default():
    for case in load_cases():
        for kind in ("near", "far", "exception"):
            seen = set()
            for rotation in range(3):
                text, codes = render_question(case, kind, rotation)
                regular = next(c for c, key in codes.items() if key == case.default)
                assert f"常规操作为 {regular}。" in text
                seen.add(next(c for c, key in codes.items() if key == case.target))
            assert seen == set("ABC")


def test_rotation_freezes_guidance_and_checks_original_input(tmp_path: Path):
    from benchmark.rotation import replay

    case = load_cases()[0]
    rows = experiment([case], Recorder(case.default), Recorder(case.target), tmp_path / "r.db")
    target = Recorder(case.target)
    trials = replay({"cases": rows}, target, 1)
    assert len(target.calls) == 6
    for i, p in enumerate(trials[0]["probes"]):
        assert case.correction not in str(target.calls[2 * i])
        assert case.correction in str(target.calls[2 * i + 1])
        assert p["codes"] != rows[0]["probes"][i]["codes"]
        assert set(p["arms"]) == {"A", "E"}
    rows[0]["probes"][0]["learned"]["prompt"] += "changed"
    with pytest.raises(ValueError, match="Input changed"):
        replay({"cases": rows}, target, 2)


def test_original_error_and_exception_are_scored_separately(tmp_path: Path):
    from benchmark.transfer_report import effects

    case = load_cases()[0]
    rows = experiment([case], Recorder(case.default), Recorder(case.default), tmp_path / "c.db")
    for probe in rows[0]["probes"][:2]:
        probe["arms"]["E"]["action"] = case.target
    score = effects(rows, "A", "E")
    assert score["fixed"] == 2 and score["strict"] == 1
    assert score["leave_one_out"] is None
    rows[0]["probes"][2]["arms"]["E"]["action"] = case.target
    score = effects(rows, "A", "E")
    assert score["fixed"] == 2 and score["strict"] == 0
    assert score["exception"]["losses"] == 1


def test_report_checks_reversal_and_uses_only_shared_cases(tmp_path: Path):
    from copy import deepcopy

    from benchmark.growth import DATA
    from benchmark.local_models import fingerprint
    from benchmark.transfer_report import render

    case, second = load_cases()[:2]
    rows = experiment([case], Recorder(case.default), Recorder(case.target), tmp_path / "d.db")
    rows += experiment([second], Recorder(second.default), Recorder(second.target),
                       tmp_path / "e.db")
    files = {role: {"name": role, "sha256": role} for role in ("source", "target", "server")}
    report: dict[str, Any] = {
        "dataset_sha256": fingerprint(DATA), "files": files, "cases": rows,
        "protocol": "cross-model-v1", "mem0ai": None,
    }
    with pytest.raises(ValueError, match="reverse"):
        render([report, report])
    reverse = deepcopy(report)
    reverse["files"].update(source=files["target"], target=files["source"])
    reverse["cases"][1].update(status="correct", probes=[])
    output = render([report, reverse])
    assert "共同触发纠正的规则数为 1" in output and "gift_refund" in output
    assert "D-A" not in output
    reverse["dataset_sha256"] = "mismatch"
    with pytest.raises(ValueError, match="dataset"):
        render([report, reverse])


def test_local_calls_do_not_reuse_messages_or_prompt_cache():
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        reply = "A" if len(requests) == 1 else "not a choice"
        return httpx.Response(200, json={"choices": [{"message": {"content": reply}}]})

    codes = {"A": "first", "B": "second", "C": "third"}
    transport = httpx.MockTransport(respond)
    with httpx.Client(base_url="http://localhost", transport=transport) as client:
        model = ChoiceModel(client)
        assert model([{"role": "user", "content": "previous"}], codes) == "first"
        with pytest.raises(ValueError, match="Invalid action"):
            model([{"role": "user", "content": "current"}], codes)
    assert requests[1]["messages"] == [{"role": "user", "content": "current"}]
    assert all(r["cache_prompt"] is False and r["temperature"] == 0 for r in requests)
    assert all(r["max_tokens"] == 1 and "first" not in str(r) for r in requests)


def test_contaminated_memory_is_not_scored(tmp_path: Path):
    class OtherScope(Memory):
        def search(self, scope, question):
            return "different user's feedback"

    case = load_cases()[0]
    target = Recorder(case.target)
    with pytest.raises(RuntimeError, match="unrelated memory"):
        experiment([case], Recorder(case.default), target, tmp_path / "a.db", OtherScope())
    assert not target.calls


def test_no_exposure_when_source_output_invalid_or_unrelated(tmp_path: Path):
    case = load_cases()[0]
    other = next(k for k in case.actions if k not in (case.target, case.default))
    for choice, expected in [(other, "other_error"), ("unknown", "invalid")]:
        memory = Memory()
        target = Recorder(case.target)
        row = experiment([case], Recorder(choice), target, tmp_path / expected, memory)[0]
        assert row["status"] == expected
        assert not target.calls and not memory.writes
