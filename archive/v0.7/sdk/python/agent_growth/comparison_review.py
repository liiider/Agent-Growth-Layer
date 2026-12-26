"""Offline comparison reviews for a trusted host. Nothing here approves or executes a rule."""

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Literal

from agent_growth._review_choices import allocate, offers
from agent_growth.comparisons import ComparisonPlan, _Case, review_comparisons

from server.models.standard import Record, Revision
from server.models.tracking import Identifier
from server.storage.events import digest

__all__ = [
    "ComparisonAnswer", "ComparisonFinding", "ComparisonQuestion", "ComparisonSchedule",
    "schedule_comparisons",
]

Rows = list[dict[str, Any]]
_Judgement = Literal["left", "right", "neither"]


class _Label(Record):
    run_id: Identifier
    winner: _Judgement


class ComparisonAnswer(_Label):
    """The caller is responsible for verifying the judgement, authority and original evidence."""

    question_id: Revision


@dataclass(frozen=True, slots=True)
class ComparisonQuestion:
    workflow: str
    revision: str
    role: str
    run_id: str
    question_id: str

    def answer(self, winner: str) -> ComparisonAnswer:
        return ComparisonAnswer.model_validate({
            "run_id": self.run_id, "winner": winner, "question_id": self.question_id,
        })


@dataclass(frozen=True, slots=True)
class ComparisonFinding:
    """Roles that passed this limited check still need separate approval and publication."""

    proposal: ComparisonPlan
    roles: tuple[str, ...]
    conflicts: tuple[str, ...]
    exam_ids: tuple[str, ...]


def _parse(cases: Rows) -> list[_Case]:
    if not isinstance(cases, list) or not cases:
        raise ValueError("Supply authorized historical cases.")
    rows = sorted((_Case.model_validate(q) for q in cases), key=lambda q: q.run_id)
    if len(rows) != len({q.run_id for q in rows}):
        raise ValueError("Each task must have its own identifier.")
    return rows


def _snapshot(rows: list[_Case], limit: int) -> str:
    return digest(["comparison-schedule-1", limit, [q.model_dump(mode="json") for q in rows]])


def _question(row: _Case, binding: str) -> ComparisonQuestion:
    return ComparisonQuestion(row.workflow, row.revision, row.role, row.run_id,
                              digest([binding, row.run_id]))


def _verify(
    questions: tuple[ComparisonQuestion, ...], answers: list[ComparisonAnswer],
) -> dict[str, _Judgement]:
    needed = {q.run_id: q.question_id for q in questions}
    if not isinstance(answers, list) or len(answers) != len(questions):
        raise ValueError("Complete every assigned review.")
    result = {}
    for response in answers:
        if not isinstance(response, ComparisonAnswer):
            raise ValueError("Supply answers to the assigned questions.")
        if needed.pop(response.run_id, None) != response.question_id:
            raise ValueError("Repeated or mismatched review.")
        result[response.run_id] = response.winner
    return result


def _exam_cases(
    rows: list[_Case], plan: ComparisonPlan, roles: tuple[str, ...], binding: str,
) -> tuple[ComparisonQuestion, ...]:
    if len(plan.operations) != 1:
        return ()
    chosen = plan.operations[0].field
    available = {}
    for q in sorted(rows, key=lambda r: digest(["exam", 0, r.run_id])):
        if q.role in roles and (sign := q.signs.get(chosen)) in ("lt", "gt"):
            available.setdefault((q.role, sign), q)
    stamp = digest([binding, plan.history_sha256])
    checks = []
    for role in roles:
        if (role, "lt") in available and (role, "gt") in available:
            for sign in ("lt", "gt"):
                checks.append(_question(available[role, sign], stamp))
    return tuple(checks)


@dataclass(frozen=True, slots=True)
class ComparisonSchedule:
    """A reproducible assignment for an explicitly authorized, current batch."""

    snapshot: str
    limit: int
    reserved: int
    restricted_workflows: tuple[str, ...]
    teaching: tuple[ComparisonQuestion, ...] = field(repr=False)
    _seats: tuple[tuple[str, tuple[str, ...]], ...] = field(repr=False)

    def _prepare(
        self, cases: Rows, teaching: list[ComparisonAnswer],
    ) -> tuple[dict[str, _Case], list[ComparisonPlan], tuple[ComparisonQuestion, ...]]:
        rows = _parse(cases)
        if _snapshot(rows, self.limit) != self.snapshot:
            raise ValueError("History, roles or revision changed. Prepare a new batch.")
        answers = _verify(self.teaching, teaching)
        examples: dict[str, Rows] = defaultdict(list)
        other: dict[str, list[_Case]] = defaultdict(list)
        for row in rows:
            if row.run_id in answers:
                data = row.model_dump(exclude={"role"})
                examples[row.workflow].append({**data, "winner": answers[row.run_id]})
            else:
                other[row.workflow].append(row)
        plans, exam = [], []
        for key, seats in self._seats:
            plan = review_comparisons(examples[key])
            plans.append(plan)
            exam.extend(_exam_cases(other[key], plan, seats, self.snapshot))
        return {q.run_id: q for q in rows}, plans, tuple(exam)

    def exams(
        self, cases: Rows, teaching: list[ComparisonAnswer],
    ) -> tuple[ComparisonQuestion, ...]:
        """Recheck the authorized batch and request disjoint cases for each role."""
        return self._prepare(cases, teaching)[2]

    def assess(
        self, cases: Rows, teaching: list[ComparisonAnswer], exams: list[ComparisonAnswer],
        *, known: Rows | None = None,
    ) -> tuple[ComparisonFinding, ...]:
        """Disclose all independently verified outcomes in known, including counterexamples.

        A contradiction suspends the whole workflow for inspection. A missing field does
        not confirm a policy. Unverified reports and withdrawals require host handling.
        """
        rows, plans, questions = self._prepare(cases, teaching)
        outcomes = _verify(questions, exams)
        supplied = set()
        if known is not None:
            if not isinstance(known, list):
                raise ValueError("Supply a list of verified outcomes.")
            for item in known:
                answer = _Label.model_validate(item)
                if answer.run_id in supplied or answer.run_id not in rows:
                    raise ValueError("Unknown or repeated source.")
                supplied.add(answer.run_id)
                if outcomes.setdefault(answer.run_id, answer.winner) != answer.winner:
                    raise ValueError("Exam and independent report conflict.")
        by_workflow: dict[str, list[str]] = defaultdict(list)
        for run_id in outcomes:
            by_workflow[rows[run_id].workflow].append(run_id)
        roles: dict[str, set[str]] = defaultdict(set)
        ids: dict[str, list[str]] = defaultdict(list)
        for question in questions:
            roles[question.workflow].add(question.role)
            ids[question.workflow].append(question.run_id)
        findings = []
        for plan in plans:
            conflicts = []
            key = plan.workflow
            for run_id in by_workflow[key]:
                expected = plan.preview(workflow=key, revision=plan.revision,
                                        signs=dict(rows[run_id].signs))
                if expected and outcomes[run_id] != expected:
                    conflicts.append(run_id)
            eligible = () if conflicts else tuple(sorted(roles[key]))
            findings.append(ComparisonFinding(plan, eligible, tuple(sorted(conflicts)),
                                              tuple(ids[key])))
        return tuple(findings)


def schedule_comparisons(cases: Rows, *, limit: int) -> ComparisonSchedule:
    """Choose teaching and independent exam requests without seeing winners.

    Supply cases with workflow, revision, run_id, role and signs. Each workflow must
    describe one policy shared by the included roles. This does not verify permissions.
    See restricted_workflows when more than 32 teaching representatives were possible.
    """
    if type(limit) is not int or limit < 0:
        raise ValueError("Use a non-negative inquiry limit.")
    rows = _parse(cases)
    options, limited = offers(rows)
    cost, chosen = allocate(options, limit)
    snapshot = _snapshot(rows, limit)
    index = {q.run_id: q for q in rows}
    questions = tuple(_question(index[k], snapshot) for offer, _ in chosen for k in offer.ids)
    seats = tuple((offer.workflow, roles) for offer, roles in chosen)
    return ComparisonSchedule(snapshot, limit, cost, limited, questions, seats)
