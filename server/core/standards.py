"""A standard never executes tools or substitutes for the host's permission checks."""

from server.models.exam import ExamCase
from server.models.standard import Decision, Proposal, Request, ValidationCase


def evaluate_cases(draft: Proposal, tests: list[ValidationCase]) -> list[ExamCase]:
    roles: tuple[str | None, ...] = draft.roles if draft.require_role_exams else (None,)
    if {row.role for row in tests} != set(roles):
        raise ValueError("Supply the requested exam coverage for the approved roles.")
    needed = {None, *(item.value for item in draft.examples)}
    for role in roles:
        if not needed <= {row.value for row in tests if row.role == role}:
            raise ValueError("Test each value and missing evidence.")
    sources = {ex.evidence for ex in draft.examples}
    evidence = {row.evidence for row in tests}
    if sources & evidence or len(evidence) != len(tests):
        raise ValueError("Use separate execution references for each test.")
    return [
        ExamCase(
            input=draft.field,
            context=({"value": row.value, "role": row.role} if draft.require_role_exams
                     else {"value": row.value}),
            execution_id=row.evidence,
            actual_output=_output(draft.action(row.value)),
            expected_behavior=[_output(row.expected)],
        )
        for row in tests
    ]


def _output(action: str | None) -> str:
    return f"<suggest:{action}>" if action is not None else "<defer>"


def decide(draft: Proposal | None, request: Request) -> Decision:
    if draft is None:
        return Decision(run_id=request.run_id, revision=None, action=None, reason="unavailable")
    if request.role not in draft.roles or request.risk_level == "high":
        return Decision(run_id=request.run_id, revision=None, action=None, reason="restricted")
    action = draft.action(request.facts.get(draft.field))
    if not action:
        return Decision(
            run_id=request.run_id, revision=draft.revision, action=None, reason="unknown",
        )
    if action not in request.allowed_actions:
        return Decision(run_id=request.run_id, revision=None, action=None, reason="restricted")
    return Decision(run_id=request.run_id, revision=draft.revision, action=action, reason="matched")
