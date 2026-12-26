"""Exercise a real pytest command with a versioned verification rule and a fresh local DB."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_growth import Guidance
from fastapi.testclient import TestClient

from server.config import Settings
from server.core.skill_policy import next_version
from server.main import create_app
from server.storage.events import digest

ROOT = Path(__file__).resolve().parents[1]
SCOPE = {"agent_id": "project-ci", "domain": "software_engineering", "intent": "code_change"}
DIRECTIVE = "Run pytest and report the exit code and the names of failed tests."
TRAINING = "tests/test_guidance_contract.py"
PROBE = "tests/test_evidence_access.py::test_feedback_is_accessible_only_via_scoped_read"
PYTEST_ARGS = ("-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=short")
Result = dict[str, Any]


def _execute(target: str, directory: Path) -> Result:
    if target not in (TRAINING, PROBE):
        raise ValueError("Unknown project test.")
    args = [*PYTEST_ARGS, target]
    process = subprocess.run(
        [sys.executable, *args, "--basetemp", str(directory / f"pytest-{uuid4().hex}")],
        cwd=ROOT,
        env={**os.environ, "AGL_LLM_PROVIDER": "deterministic", "PYTHONUTF8": "1"},
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
        check=False,
    )
    if process.returncode not in (0, 1):
        raise RuntimeError(f"pytest did not complete normally (exit {process.returncode}).")
    failures = re.findall(r"^FAILED .+?::(test_\w+)", process.stdout, re.MULTILINE)
    summary = re.findall(r"^\d+ (?:failed|passed).*? in [0-9.]+s", process.stdout, re.MULTILINE)
    if not summary or (process.returncode == 1 and not failures):
        raise RuntimeError("No usable pytest evidence. Inspect the command locally.")
    return {
        "command": "python " + " ".join(args),
        "exit_code": process.returncode,
        "summary": summary[-1],
        "failures": failures,
    }


def _post(client: TestClient, path: str, payload: Result) -> Result:
    return client.post("/v1/" + path, json=payload).raise_for_status().json()


def _train(client: TestClient, evidence: Result) -> tuple[Result, Result]:
    if evidence["exit_code"] != 0:
        raise RuntimeError("SDK controls must pass before running the probe.")
    created = _post(
        client,
        "experiences",
        {
            **SCOPE,
            "event_id": "training",
            "user_input": TRAINING,
            "agent_output": json.dumps(evidence),
            "result_status": "succeeded",
            "execution_refs": [digest(evidence)],
            "feedback": DIRECTIVE,
        },
    )
    exp = client.get("/v1/experiences/" + created["experience_id"]).raise_for_status().json()
    skill = _post(
        client,
        "skills/build",
        {
            **SCOPE,
            "name": "Report project verification",
            "cognition_ids": exp["cognition_ids"],
        },
    )["skill"]
    exam = _post(
        client,
        f"skills/{skill['id']}/exam",
        {
            "evaluator": "checks",
            "case_version": "pytest-v1",
            "skill_version": skill["version"],
            "cases": [
                {
                    "input": TRAINING,
                    "tool_result": json.dumps(evidence),
                    "expected_behavior": ["passed", '"exit_code": 0'],
                    "forbidden_behavior": [" failed"],
                }
            ],
        },
    )
    if not exam["passed"]:
        raise RuntimeError("SDK control evidence was rejected.")
    return skill, exam


def record(directory: Path, execute: Callable[[str, Path], Result] = _execute) -> Result:
    directory.mkdir(parents=True, exist_ok=False)
    settings = Settings(
        database_url=f"sqlite:///{(directory / 'trace.db').resolve().as_posix()}",
        seed_skills_dir=ROOT / "templates" / "seed_skills",
        llm_provider="deterministic",
        audit_token="",
    )
    with TestClient(create_app(settings)) as client:
        control = execute(TRAINING, directory)
        skill, exam = _train(client, control)
        task = {**SCOPE, "task_id": "feedback-read", "run_id": uuid4().hex}
        guide = _post(client, "guidance", {**task, "context": {"message": PROBE}})
        # This host only accepts its known verification action. Never execute model-supplied code.
        selected = [s for s in guide["guidance"]["verified_skills"] if s["id"] == skill["id"]]
        prompt = Guidance({"verified_skills": selected}).to_prompt()
        if len(selected) != 1 or DIRECTIVE not in prompt:
            raise RuntimeError("Expected verified directive is missing.")
        outcome = execute(PROBE, directory)
        failed = outcome["exit_code"] != 0
        submitted = {
            **task,
            "event_id": "test-result",
            "guidance_id": guide["id"],
            "injected_rules": [{"id": s["id"], "version": s["version"]} for s in selected],
            "execution_refs": [digest(outcome)],
            "result_status": "failed" if failed else "succeeded",
            "user_input": PROBE,
            "agent_output": json.dumps(outcome),
        }
        created = _post(client, "experiences", submitted)
        if _post(client, "experiences", submitted) != created:
            raise RuntimeError("Retransmission did not return the original receipt.")
        correction_id = None
        if failed:
            correction = _post(
                client,
                "feedback",
                {
                    "experience_id": created["experience_id"],
                    "feedback_type": "manual_override",
                    "event_id": "follow-up",
                    "content": "Inspect the scoped feedback read failure and rerun the same test.",
                },
            )
            correction_id = correction["feedback_id"]
        path = "/v1/skills/" + skill["id"]
        revised = (
            client.patch(
                path,
                json={
                    "skill_version": skill["version"],
                    "procedure": [DIRECTIVE, "Link the test output to its run."],
                },
            )
            .raise_for_status()
            .json()
        )
        original = client.get(path + "/versions/" + skill["version"]).raise_for_status().json()
        trace = (
            client.get("/v1/audit/run/" + task["run_id"], params=SCOPE)
            .raise_for_status()
            .json()["sources"]
        )
        history = (
            client.get(
                "/v1/audit/skill/" + skill["id"],
                params={
                    **SCOPE,
                    "version": skill["version"],
                },
            )
            .raise_for_status()
            .json()["sources"]
        )
        exp = trace["experiences"][0]
        report = {
            "host": "local-pytest",
            "control": control,
            "outcome": outcome,
            "task_id": task["task_id"],
            "run_id": task["run_id"],
            "guidance_id": guide["id"],
            "returned_count": len(guide["rules"]),
            "injected_rules": exp["injected_rules"],
            "prompt_digest": digest(prompt),
            "execution_refs": exp["execution_refs"],
            "experience_id": exp["id"],
            "correction_id": correction_id,
            "feedback_refs": [item["id"] for item in trace["feedback"]],
            "original": original,
            "exam_id": exam["exam_id"],
            "source": history["cognitions"],
            "selection": history["guidance"][0],
            "revision": revised["version"],
            "revision_status": revised["status"],
        }
    validate(report)
    with (directory / "trace.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
    return report


def _validate_command(result: Result, target: str) -> None:
    code = result["exit_code"]
    if (
        result["command"] != "python " + " ".join([*PYTEST_ARGS, target])
        or type(code) is not int
        or code not in (0, 1)
        or (target == TRAINING and code != 0)
    ):
        raise ValueError("Unexpected project command or control result.")
    expected_failures = [PROBE.split("::")[1]] if code else []
    summary = r"1 failed\b" if code else r"[1-9]\d* passed\b"
    if result["failures"] != expected_failures or not re.match(summary, result["summary"]):
        raise ValueError("Exit code and reported test results disagree.")


def _validate_prompt(original: Result, saved_digest: str) -> None:
    # The only control case has to pass all checks, so its recorded skill score is 1.
    selected = {
        "name": original["name"],
        "instructions": original["procedure"],
        "constraints": original["constraints"],
        "evidence_refs": original["evidence_refs"],
        "exam_score": 1.0,
    }
    prompt = Guidance({"verified_skills": [selected]}).to_prompt()
    if original["procedure"] != [DIRECTIVE] or digest(prompt) != saved_digest:
        raise ValueError("The skill snapshot does not match the injected prompt digest.")


def validate(report: Result) -> None:
    original, selection = report["original"], report["selection"]
    _validate_command(report["control"], TRAINING)
    _validate_command(report["outcome"], PROBE)
    _validate_prompt(original, report["prompt_digest"])
    ref = {"id": original["skill_id"], "version": original["version"]}
    if report["injected_rules"] != [ref] or selection["injected"] is not True:
        raise ValueError("Missing injection confirmation.")
    if (
        report["host"] != "local-pytest"
        or report["task_id"] != "feedback-read"
        or selection["task_id"] != report["task_id"]
        or selection["position"] != 0
        or report["returned_count"] < 1
        or selection["id"] != report["guidance_id"]
        or selection["run_id"] != report["run_id"]
        or selection["exam_id"] != report["exam_id"]
        or selection["version"] != ref["version"]
        or selection["experience_id"] != report["experience_id"]
        or report["revision"] != next_version(ref["version"])
        or report["revision_status"] != "candidate"
        or not report["source"]
        or [c["id"] for c in report["source"]] != original["evidence_refs"]
    ):
        raise ValueError("Skill lineage does not match the recorded run.")
    if report["execution_refs"] != [digest(report["outcome"])]:
        raise ValueError("Command output digest mismatch.")
    if report["outcome"]["exit_code"]:
        if not report["correction_id"] or report["feedback_refs"] != [report["correction_id"]]:
            raise ValueError("Failed run has no traceable correction.")
    elif report["correction_id"] is not None or report["feedback_refs"]:
        raise ValueError("Unexpected correction on a successful test run.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--replay", type=Path, help="Check an existing report without running tests"
    )
    args = parser.parse_args()
    if args.replay:
        validate(json.loads(args.replay.read_text(encoding="utf-8")))
        print("Saved trace is internally consistent.")
        return 0
    directory = ROOT / "data" / "verification" / uuid4().hex
    report = record(directory)
    print(directory / "trace.json")
    print(report["outcome"])
    return report["outcome"]["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
