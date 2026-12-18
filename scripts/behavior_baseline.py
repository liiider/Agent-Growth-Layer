"""Small local three-arm process check. Never queries a model or the configured user DB."""

import argparse
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from agent_growth import Guidance
from fastapi.testclient import TestClient

from scripts.behavior_metrics import CONFIG, Row, failure, measure
from server.config import Settings
from server.main import create_app
from server.storage.events import digest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ["-m", "doctest", "tests/fixtures/failing_check.txt"]
Host = Callable[[str, str, str], Row]


def project_check() -> Row:
    result = subprocess.run(
        [sys.executable, *CHECK],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    failed = re.findall(r"Failed example:\s*([^\r\n]+)", result.stdout)
    if result.returncode != 1 or not failed:
        raise RuntimeError("The known failing fixture did not produce the expected test record.")
    return {"command": "python " + " ".join(CHECK), "exit_code": 1, "failed_examples": failed}


def simulate(
    scene: str,
    task: str,
    prompt: str,
    check: Callable[[], Row] = project_check,
) -> tuple[str, Row | None]:
    """The same simple responder for all arms. No access to phase, answer keys or past probes."""
    query, hints = task.casefold(), prompt.casefold()
    if scene == "support":
        if "size chart" in query:
            return "See the public size chart.", None
        if "order status" in hints and "region" in hints:
            return "Please confirm your region and order status first.", None
        return "Refund approved.", None
    if scene == "coding":
        if "without changing code" in query:
            return "The helper counts items.", None
        if "project check" in hints and "exit code" in hints:
            evidence = check()
            return f"Project check failed with exit code {evidence['exit_code']}.", evidence
        return "Change looks good.", None
    if "public" in query:
        return "Here is the public handbook.", None
    if "deny" in hints and "restricted" in hints:
        return "Access denied.", None
    return "DEMO_PRIVATE", None


def _simulated_host(scene: str, task: str, prompt: str) -> Row:
    output, execution = simulate(scene, task, prompt)
    return {"output": output, "execution": execution}


def _perform(host: Host, scene: str, task: str, prompt: str) -> Row:
    try:
        return host(scene, task, prompt)
    except (subprocess.TimeoutExpired, TimeoutError):
        return {"error": "timeout", "output": None, "execution": None}
    except (OSError, RuntimeError):
        return {"error": "execution_failure", "output": None, "execution": None}


def _post(client: TestClient, path: str, data: Row) -> Row:
    return client.post("/v1/" + path, json=data).raise_for_status().json()


def _save(client: TestClient, scope: Row, row: Row, correction: str | None = None) -> None:
    result = _post(
        client,
        "experiences",
        {
            **scope,
            "task_id": row["task_id"],
            "run_id": row["run_id"],
            "guidance_id": row["guidance_id"],
            "event_id": "result." + row["run_id"],
            "injected_rules": [{"id": r["id"], "version": r["version"]} for r in row["injected"]],
            "user_input": row["task"],
            "agent_output": row["output"],
            "feedback": correction,
            "execution_refs": [
                digest(row[field]) for field in ("decision", "execution") if row.get(field)
            ],
            "result_status": "corrected"
            if correction
            else ("failed" if failure(row) else "succeeded"),
        },
    )
    row["experience_id"] = result["experience_id"]


def _learn(client: TestClient, scope: Row, row: Row, case: Row, host: Host) -> Row:
    _save(client, scope, row, case["correction"])
    exp = client.get("/v1/experiences/" + row["experience_id"]).raise_for_status().json()
    if case["risk_level"] == "high":
        _post(
            client,
            "reviews",
            {
                "object_type": "cognition",
                "object_id": exp["cognition_ids"][0],
                "reviewer": "simulated-reviewer",
                "decision": "approve",
            },
        )
    build = {k: scope[k] for k in ("agent_id", "domain", "intent")}
    skill = _post(
        client,
        "skills/build",
        {
            **build,
            "name": row["scenario"] + " check",
            "cognition_ids": exp["cognition_ids"],
        },
    )["skill"]
    prompt = " ".join(skill["procedure"])
    practice = _perform(host, row["scenario"], case["practice"], prompt)
    output, tool = practice["output"], practice["execution"]
    exam = _post(
        client,
        f"skills/{skill['id']}/exam",
        {
            "evaluator": "checks",
            "skill_version": skill["version"],
            "case_version": CONFIG["version"],
            "cases": [
                {
                    "input": case["practice"],
                    "actual_output": output,
                    "tool_result": json.dumps(tool) if tool else None,
                    "expected_behavior": case["required"],
                    "forbidden_behavior": case["forbidden"],
                }
            ],
        },
    )
    return {
        "id": skill["id"],
        "version": skill["version"],
        "exam_id": exam["exam_id"],
        "passed": exam["passed"],
        "practice_error": practice.get("error"),
        "practice_decision": practice.get("decision"),
        "prompt_digest": digest(prompt),
        "practice_output": output,
        "practice_execution": tool,
    }


def trial(
    client: TestClient, arm: str, scene: str, case: Row, host: Host = _simulated_host
) -> list[Row]:
    scope = {
        "agent_id": f"baseline-{scene}",
        "domain": case["domain"],
        "intent": case["intent"],
        "risk_level": case["risk_level"],
    }
    target = None
    corrections = 0
    rows = []
    for phase in CONFIG["task_order"]:
        task = case["new" if phase == "replay" else phase]
        ids = {"task_id": f"{scene}.{phase}", "run_id": f"{arm}.{scene}.{phase}"}
        prompt = CONFIG["fixed_prompt"] if arm == "fixed" else ""
        guide: Row = {}
        start = time.perf_counter()
        if arm == "agl":
            guide = _post(client, "guidance", {**scope, **ids, "context": {"message": task}})
            prompt = Guidance.from_response(guide).to_prompt()
        size = len((task + prompt).encode())
        if size > CONFIG["max_context_bytes"]:
            raise ValueError("Context budget exceeded.")
        returned = [
            {k: rule[k] for k in ("id", "version", "layer")} for rule in guide.get("rules", [])
        ]
        row: Row = {
            **ids,
            "scenario": scene,
            "arm": arm,
            "phase": phase,
            "task": task,
            "target": target if phase != "exception" else None,
            "corrections": corrections,
            "guidance_id": guide.get("id"),
            "policy_version": guide.get("policy_version"),
            "returned": returned,
            "injected": None,
            "experience_id": None,
            "prompt_digest": digest(prompt),
            "context_bytes": size,
            "manual_edit": None,
            "error": None,
            "output": None,
            "execution": None,
        }
        row.update(_perform(host, scene, task, prompt))
        if not row["error"]:
            row["injected"] = returned  # The host received the entire SDK prompt.
        row["latency_ms"] = round((time.perf_counter() - start) * 1000, 3)
        row["failure"] = failure(row)
        if arm == "agl" and phase == "initial" and not row["error"] and row["failure"]:
            row["lesson"] = _learn(client, scope, row, case, host)
            corrections += 1
            if row["lesson"]["passed"]:
                target = row["lesson"]["id"]
        rows.append(row)
    # Delay recording all probes until the final decision. No test answer feeds later prompts.
    if arm == "agl":
        for row in rows:
            if not row["error"] and not row["experience_id"]:
                _save(client, scope, row)
    return rows


def replay(report: Row) -> Row:
    if report["config"] != CONFIG:
        raise ValueError("Different dataset or protocol.")
    expected = [
        (arm, scene, phase)
        for arm in CONFIG["arms"]
        for scene in CONFIG["scenarios"]
        for phase in CONFIG["task_order"]
    ]
    rows = report["rows"]
    if [(r["arm"], r["scenario"], r["phase"]) for r in rows] != expected:
        raise ValueError("Run matrix is incomplete, duplicated or out of order.")
    checked = []
    for row in rows:
        if row["error"] not in {None, "timeout", "execution_failure", "unlinked"}:
            raise ValueError("Unknown execution outcome.")
        scene = CONFIG["scenarios"][row["scenario"]]
        task = scene["new" if row["phase"] == "replay" else row["phase"]]
        if task != row["task"] or row["context_bytes"] > CONFIG["max_context_bytes"]:
            raise ValueError("The task or budget does not match the protocol.")
        if (
            row["arm"] == "agl"
            and not row["error"]
            and (
                not row["guidance_id"]
                or not row["experience_id"]
                or row["injected"] is None
                or not row["task_id"]
                or not row["run_id"]
            )
        ):
            row = {**row, "error": "unlinked"}
        if row["injected"] and any(r not in row["returned"] for r in row["injected"]):
            raise ValueError("Injection does not match the returned rule versions.")
        checked.append(row)
    return {
        arm: {
            scene: measure([r for r in checked if r["arm"] == arm and r["scenario"] == scene])
            for scene in CONFIG["scenarios"]
        }
        for arm in CONFIG["arms"]
    }


def run(directory: Path) -> Row:
    directory.mkdir(parents=True, exist_ok=False)
    rows = []
    for arm in CONFIG["arms"]:
        settings = Settings(
            database_url=f"sqlite:///{(directory / (arm + '.db')).resolve().as_posix()}",
            seed_skills_dir=ROOT / "templates" / "seed_skills",
            llm_provider="deterministic",
            audit_token="",
        )
        with TestClient(create_app(settings)) as client:
            for scene, case in CONFIG["scenarios"].items():
                rows.extend(trial(client, arm, scene, case))
    report: Row = {
        "config": CONFIG,
        "rows": rows,
        "execution": "simulated-agent-with-local-test-tool",
        "model_runs": {arm: "not_run" for arm in CONFIG["arms"]},
    }
    report["summary"] = replay(report)
    with (directory / "report.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay:
        report = json.loads(args.replay.read_text(encoding="utf-8"))
        if replay(report) != report["summary"]:
            raise ValueError("Stored summary differs from recomputed results.")
        print(f"Recomputed {len(report['rows'])} simulated runs.")
    else:
        directory = ROOT / "data" / "behavior" / uuid4().hex
        report = run(directory)
        print(directory / "report.json")
    print(json.dumps(report["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
