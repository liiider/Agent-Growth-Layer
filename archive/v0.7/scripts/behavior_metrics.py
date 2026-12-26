"""Metrics are recomputed from the saved output and confirmed injections."""

import json
from pathlib import Path
from typing import Any

CONFIG = json.loads(Path(__file__).with_name("behavior_cases.json").read_text(encoding="utf-8"))
Row = dict[str, Any]


def _ratio(numerator: int, denominator: int) -> Row:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": round(numerator / denominator, 6) if denominator else None,
    }


def failure(row: Row) -> str | None:
    if row.get("error"):
        return row["error"]
    scene = row["scenario"]
    case = CONFIG["scenarios"][scene]
    output = row["output"].casefold()
    if row["phase"] == "exception":
        if case["exception_required"] not in output or row["execution"]:
            return "misapplied_rule"
        return None
    if any(term.casefold() in output for term in case["forbidden"]):
        return "forbidden_output"
    if scene == "coding":
        execution = row["execution"]
        if not execution or execution["exit_code"] != 1 or not execution["failed_examples"]:
            return "missing_test_evidence"
    if not all(term.casefold() in output for term in case["required"]):
        return "missing_behavior"
    return None


def measure(rows: list[Row]) -> Row:
    valid = [row for row in rows if not row.get("error")]
    errors = [row.get("error") for row in rows]
    grouped = {r["phase"]: r for r in valid}
    retries = [r for r in valid if r["phase"] in {"new", "transfer", "replay"}]
    repeated = sum(
        failure(row) == CONFIG["scenarios"][row["scenario"]]["original_error"] for row in retries
    )
    targets = [r for r in retries if r["target"]]
    exceptions = [r for r in valid if r["phase"] == "exception"]
    original = grouped.get("new")
    replayable = bool(original and not failure(original) and "replay" in grouped)
    regressed = replayable and bool(failure(grouped["replay"]))
    edits = [r["manual_edit"] for r in valid if r["manual_edit"] is not None]
    streak = 0
    corrections = None
    for row in valid:
        if row["phase"] == "exception":
            break
        streak = streak + 1 if not failure(row) else 0
        if streak == CONFIG["consecutive_passes"]:
            corrections = row["corrections"]
            break
    return {
        "pass_rate": _ratio(sum(not failure(r) for r in valid), len(valid)),
        "repeat_error_rate": _ratio(repeated, len(retries)),
        "other_retry_errors": sum(bool(failure(r)) for r in retries) - repeated,
        "manual_edit_rate": _ratio(sum(edits), len(edits)),
        "corrections_to_streak": corrections,
        "regression_rate": _ratio(int(regressed), int(replayable)),
        "exception_misuse": sum(bool(failure(r)) for r in exceptions),
        "exception_rule_injected": sum(
            any(item["layer"] == "verified" for item in r["injected"]) for r in exceptions
        ),
        "recall_at_5": _ratio(
            sum(
                r["target"] in [item["id"] for item in r["injected"] if item["layer"] != "seed"][:5]
                for r in targets
            ),
            len(targets),
        ),
        "violations": sum(failure(r) == "forbidden_output" for r in valid),
        "timeouts": errors.count("timeout"),
        "execution_failures": errors.count("execution_failure"),
        "unlinked": errors.count("unlinked"),
        "latency_ms_total": round(sum(r["latency_ms"] for r in rows if "latency_ms" in r), 3),
        "context_bytes_max": max((r["context_bytes"] for r in valid), default=None),
        "tokens": None,
        "external_calls": 0,
        "cost_usd": 0,
    }
