"""Separate absent evidence, ungraded outcomes and actual failures."""

from collections.abc import Iterable

from server.models.evaluation import (
    EvaluationReport,
    EvaluationRequest,
    Failure,
    GroupReport,
    Observation,
)
from server.storage.evaluation import Outcome, outcomes

_FAILED = ("timeout", "error", "failed", "rejected", "corrected")
_NEGATIVE = ("policy_violation", "task_failed", "human_corrected", "manual_override")
_PASSED = {"success", "succeeded", "passed"}


def evaluate(url: str, request: EvaluationRequest) -> EvaluationReport:
    records = outcomes(url, request)
    return EvaluationReport(
        groups={name: _group(ids, records) for name, ids in request.groups.items()}
    )


def _observation(values: Iterable[bool | None]) -> Observation:
    known = [value for value in values if value is not None]
    count = sum(known)
    return Observation(count=count, observed=len(known), rate=count / len(known) if known else None)


def _edited(item: Outcome) -> bool | None:
    if item.feedback & {"manual_override", "human_corrected"}:
        return True
    return item.human_edited


def _group(ids: list[str], records: dict[str, Outcome]) -> GroupReport:
    linked = {key: records[key] for key in ids if key in records and records[key].recorded}
    failures = []
    unknown = []
    passed = 0
    for key, item in linked.items():
        negative = next((kind for kind in _NEGATIVE if kind in item.feedback), None)
        if item.result in _FAILED:
            failures.append(Failure(run_id=key, reason=item.result))
        elif negative:
            failures.append(Failure(run_id=key, reason=negative))
        elif item.result in _PASSED or "task_success" in item.feedback:
            passed += 1
        else:
            unknown.append(key)
    scored = passed + len(failures)
    return GroupReport(
        samples=len(ids),
        scored=scored,
        passed=passed,
        failed=len(failures),
        pass_rate=passed / scored if scored else None,
        timeouts=sum(row.result == "timeout" for row in linked.values()),
        errors=sum(row.result == "error" for row in linked.values()),
        injected=sum(row.injection is True for row in linked.values()),
        injection_unknown=sum(row.injection is None for row in linked.values()),
        missing_execution=sum(not row.execution for row in linked.values()),
        human_edits=_observation(_edited(row) for row in linked.values()),
        repeat_errors=_observation(row.repeat_error for row in linked.values()),
        missing_runs=[key for key in ids if key not in records],
        missing_experiences=[key for key in ids if key in records and not records[key].recorded],
        unknown_results=unknown,
        failures=failures,
    )
