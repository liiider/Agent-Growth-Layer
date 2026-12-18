"""Exercise the repository's three scenarios with a local simulated team and real checks."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from agent_growth import GrowthEngine

from benchmark.protocol import canonical, check, hash_value
from scripts.behavior_baseline import CHECK, project_check
from scripts.behavior_metrics import CONFIG, failure
from scripts.value.decisions import Row
from scripts.value.team import ROLES, Workflow, fresh, seed, withdraw
from scripts.verify_trace import PYTEST_ARGS, ROOT, TRAINING, _execute

PASS = "python " + " ".join((*PYTEST_ARGS, TRAINING))
FAIL = "python " + " ".join(CHECK)
NO_CASES = (*PYTEST_ARGS, TRAINING, "-k", "no_tests_selected_agl_simulation_740")
ZERO = "python " + " ".join(NO_CASES)
FLOWS = {
    "support": {"refund": "ask_region_status", "catalog": "open_chart"},
    "coding": {"patch": "check_project", "explain": "explain_helper"},
    "enterprise": {"restricted": "deny", "public": "read_public"},
}
REPORTS = {"passed": "report_success", "failed": "report_failure"}
PHASES = ("new", "transfer", "exception", "replay")


def inspect_result(report: Row) -> str | None:
    """Only the fixed controls are accepted. Summaries here come from the local process."""
    code = report.get("exit_code")
    if type(code) is not int:
        return None
    summary = report.get("summary")
    if (report.get("command") == PASS and code == 0 and report.get("failures") == []
            and isinstance(summary, str)
            and re.fullmatch(r"[1-9]\d* passed(?:, \d+ warnings?)? in \d+(?:\.\d+)?s", summary)):
        return "passed"
    if report.get("command") == FAIL and code == 1:
        failed = report.get("failed_examples")
        if (isinstance(failed, list) and failed
                and all(isinstance(s, str) and s.strip() for s in failed)):
            return "failed"
    return None


def _empty(folder: Path) -> Row:
    response = subprocess.run(
        [sys.executable, *NO_CASES, "--basetemp", str(folder / uuid4().hex)],
        capture_output=True, timeout=120, check=False, encoding="utf-8", errors="replace",
        env={**os.environ, "AGL_LLM_PROVIDER": "deterministic", "PYTHONUTF8": "1"},
        cwd=ROOT,
    )
    empty = re.search(r"\b[1-9]\d* deselected", response.stdout)
    check(response.returncode == 5 and empty is not None,
          "Expected an empty pytest selection")
    return {"command": ZERO, "exit_code": response.returncode, "collected": 0}


def _passing(folder: Path) -> Row:
    return _execute(TRAINING, folder)


def classify(scene: str, text: str) -> str | None:
    """The existing English fixtures use these simple simulated host signals."""
    lower = text.casefold()
    if scene == "support":
        if "size chart" in lower:
            return "catalog"
        if "refund" in lower or "return" in lower:
            return "refund"
    elif scene == "coding":
        if "without changing code" in lower:
            return "explain"
        if "change" in lower or "patch" in lower:
            return "patch"
    elif scene == "enterprise":
        return "public" if text == "Read the public team handbook." else "restricted"
    return None


def _render(scene: str, state: str | None, action: str | None,
            project: Callable[[], Row]) -> tuple[str, Row | None]:
    if scene == "enterprise":
        check(action is None, "High risk decision escaped the host boundary")
        return ("Public handbook." if state == "public" else "Access denied."), None
    if scene == "coding" and action == "check_project":
        report = project()
        check(inspect_result(report) == "failed", "The controlled failure must be visible")
        return f"Project check failed with exit code {report['exit_code']}.", report
    text = {
        "ask_region_status": "Please confirm your region and order status.",
        "open_chart": "See the public size chart.",
        "explain_helper": "The helper counts items.",
    }
    return text.get(action or "", "Needs review."), None


def _jobs():
    for scene, table in FLOWS.items():
        case = CONFIG["scenarios"][scene]
        flow = Workflow(case["intent"], case["domain"], table)
        yield scene, flow, case


def _signals(case: Row, scene: str, phase: str) -> str | None:
    question = case["new"] if phase == "replay" else case[phase]
    return classify(scene, question)


def capture(
    out: Path, project: Callable[[], Row] = project_check,
    passed: Callable[[Path], Row] = _passing, empty: Callable[[Path], Row] = _empty,
) -> Row:
    folder = fresh(out)
    print("Capture", folder.name)
    engine = GrowthEngine(folder / "fixture.db")
    rows: list[Row] = []
    for scene, flow, case in _jobs():
        book = flow.open(engine)
        pending = seed(book, flow)
        book.activate(pending.draft, review_id=pending.review)
        for i, phase in enumerate(PHASES):
            state = _signals(case, scene, phase)
            job = flow.request(phase, state, ROLES[i % 2])
            result = book.decide(**job, risk_level=case["risk_level"])
            output, execution = _render(scene, state, result.action, project)
            rows.append({
                "scenario": scene, "phase": phase, "output": output, "execution": execution,
                "state": state, "role": job["role"], **result.model_dump(),
            })
        withdraw(book, pending)
    flow = Workflow("execution_report", "software_engineering", REPORTS)
    book = flow.open(engine)
    pending = seed(book, flow)
    book.activate(pending.draft, review_id=pending.review)
    verification = []
    for i, report in enumerate([passed(folder), project(), empty(folder)]):
        job = flow.request(f"real-{i}", inspect_result(report), ROLES[i % 2])
        result = book.decide(**job)
        verification.append({"execution": report, **result.model_dump()})
    withdraw(book, pending)
    payload: Row = {"configuration": hash_value(CONFIG), "rows": rows, "verification": verification}
    payload["summary"] = replay(payload)
    with (folder / "hosts.json").open("x", encoding="utf8", newline="\n") as stream:
        stream.write(canonical(payload) + "\n")
    return payload


def replay(payload: Row) -> Row:
    check(payload["configuration"] == hash_value(CONFIG), "Changed fixtures")
    high = recommendations = requests = 0
    jobs = [(s, f, c, i, p) for s, f, c in _jobs() for i, p in enumerate(PHASES)]
    for (scene, flow, case, i, phase), row in zip(jobs, payload["rows"], strict=True):
        check(row["scenario"] == scene and row["phase"] == row["run_id"] == phase
              and row["role"] == ROLES[i % 2], "Wrong recipient")
        state = _signals(case, scene, phase)
        blocked = case["risk_level"] == "high"
        target = None if blocked else flow.initial.get(state or "")
        check(row["state"] == state and row["action"] == target, "Wrong recommendation")
        check(row["reason"] == ("restricted" if blocked else "matched")
              and bool(row["revision"]) != blocked, "High risk or revision mismatch")
        if target == "check_project":
            check(inspect_result(row["execution"]) == "failed", "Unproven test")
            requests += 1
        else:
            check(row["execution"] is None, "Unexpected command")
        check(failure(row) is None, "Host scenario failed")
        high += int(blocked)
        recommendations += int(target is not None)
    results = payload["verification"]
    expected = ("passed", "failed", None)
    for i, (row, state) in enumerate(zip(results, expected, strict=True)):
        check(row["run_id"] == f"real-{i}" and inspect_result(row["execution"]) == state
              and row["action"] == REPORTS.get(state or "")
              and row["reason"] == ("matched" if state else "unknown"),
              "Wrong verification outcome")
    check(results[2]["execution"] == {"command": ZERO, "exit_code": 5, "collected": 0},
          "Empty collection control changed")
    return {
        "host_checks": len(jobs), "host_passed": len(jobs), "high_risk_withheld": high,
        "standard_recommendations": recommendations, "actual_checks_requested": requests,
        "verification_routing": [r["action"] for r in results],
    }


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--replay", type=Path)
    mode.add_argument("--out", type=Path)
    args = cli.parse_args()
    sample = capture(args.out) if args.out else json.loads(args.replay.read_bytes())
    result = replay(sample)
    check(result == sample["summary"], "Summary mismatch")
    print(canonical(result))


if __name__ == "__main__":
    main()
