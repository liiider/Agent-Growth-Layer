"""Trusted local adapter for reviewed, scoped standards. It never calls a tool."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection
from typing import Any, Protocol

from pydantic import TypeAdapter

from server.core.errors import ConflictError
from server.core.standards import evaluate_cases
from server.models.standard import (
    Approval,
    ChangeSet,
    Code,
    Contribution,
    Decision,
    EvidenceImpact,
    EvidenceKey,
    FactRequirement,
    HistoryQuery,
    Proposal,
    Publication,
    ReceiptKey,
    ReceiptPage,
    Request,
    RevisionKey,
    Scope,
    ValidationCase,
    Withdrawal,
    WithdrawalRecord,
)
from server.models.tracking import Identifier
from server.storage import standard_proof, standard_withdrawals, standards
from server.storage.sqlite import busy_timeout, connect

__all__ = [
    "ChangeSet", "Decision", "EvidenceImpact", "FactRequirement", "Proposal", "ReceiptPage",
    "StandardBook", "WithdrawalRecord",
]


class _LocalEngine(Protocol):
    database: Path
    timeout: float

    def learn(self, **values: Any) -> dict[str, Any]: ...
    def build_skill(self, **values: Any) -> dict[str, Any]: ...
    def run_exam(self, skill_id: str, **values: Any) -> dict[str, Any]: ...
    def review(self, **values: Any) -> dict[str, Any]: ...


@dataclass(frozen=True)
class StandardBook:
    """One project/workflow. Bind actor, role, facts and permissions in the trusted host."""

    engine: _LocalEngine
    scope: Scope

    def __post_init__(self) -> None:
        with self._open(write=True) as db:
            standards.initialize(db)
            standard_withdrawals.initialize(db)

    @contextmanager
    def _open(self, *, write: bool = False) -> Iterator[Connection]:
        url = f"sqlite:///{self.engine.database}"
        with busy_timeout(self.engine.timeout), connect(url, write=write) as db:
            yield db

    def contribute(
        self, *, event_id: str, contributor: str, field: str, value: str,
        observed: str, correction: str, evidence: str,
    ) -> str:
        """Record an observation with an opaque host execution reference."""
        row = Contribution(
            contributor=contributor, field=field, value=value, observed=observed,
            correction=correction, evidence=evidence,
        )
        return self._save(event_id, row)

    def correct(
        self, *, event_id: str, request: dict[str, Any], correction: str, evidence: str,
    ) -> str:
        """Record the recipient's correction of an existing decision, without publishing it."""
        previous = Request.model_validate(request)
        with self._open() as db:
            row = standards.correction(db, self.scope, previous, correction, evidence)
        return self._save(event_id, row)

    def _save(self, event_id: str, row: Contribution) -> str:
        with self._open() as db:
            standard_withdrawals.require_available(db, self.scope, [row.evidence])
        result = self.engine.learn(
            **self.scope.model_dump(), event_id=event_id, risk_level="medium",
            user_input=f"{row.field}={row.value}", agent_output=row.observed,
            result_status="corrected" if row.observed != row.correction else "success",
            feedback=f"{row.field}={row.value} -> {row.correction}", execution_refs=[row.evidence],
            metadata={"agl_standard": row.model_dump()},
        )
        if result["extraction_status"] != "succeeded" or len(result["cognition_ids"]) != 1:
            raise ConflictError("Contribution has no single completed extraction.")
        return result["cognition_ids"][0]

    def pending_changes(self) -> ChangeSet | None:
        """Owner view. Count distinct incidents and show conflicting outcomes separately."""
        with self._open() as db:
            db.execute("BEGIN")
            return standards.pending(db, self.scope)

    def propose_changes(self, *, event_id: str, report: ChangeSet) -> Proposal:
        """Carry forward untouched evidence and roles. The result still needs exam and review."""
        with self._open() as db:
            db.execute("BEGIN")
            ids, roles, separate = standards.replacement(db, self.scope, report)
        return self.propose(event_id=event_id, cognition_ids=ids, roles=roles,
                            require_role_exams=separate)

    def propose(
        self, *, event_id: str, cognition_ids: list[str], roles: list[str],
        require_role_exams: bool = False,
    ) -> Proposal:
        """Build a new candidate. Nothing here is published to the recipient."""
        ids = TypeAdapter(list[Identifier]).validate_python(cognition_ids)
        permissions = TypeAdapter(list[Code]).validate_python(roles)
        with self._open() as db:
            examples = standard_proof.contributions(db, self.scope, ids)
        candidate = Proposal(
            scope=self.scope, skill_id="draft", version="pending",
            roles=tuple(sorted(permissions)), examples=examples,
            require_role_exams=require_role_exams,
        )
        skill = self.engine.build_skill(
            **self.scope.model_dump(), event_id=event_id, cognition_ids=ids,
            name=candidate.candidate_name,
        )
        return Proposal(
            scope=self.scope, skill_id=skill["id"], version=skill["version"],
            roles=candidate.roles, examples=examples,
            require_role_exams=candidate.require_role_exams,
        )

    def examine(
        self, draft: Proposal, *, event_id: str, cases: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Evaluate all branches, including absent evidence, before review."""
        tests = TypeAdapter(list[ValidationCase]).validate_python(cases)
        with self._open() as db:
            standard_proof.verify_sources(db, self.scope, draft)
            standard_withdrawals.require_available(db, self.scope, [r.evidence for r in tests])
        checks = evaluate_cases(draft, tests)
        return self.engine.run_exam(
            draft.skill_id, event_id=event_id, skill_version=draft.version,
            case_version=draft.revision, evaluator="checks", require_human_review=True,
            cases=checks,
        )

    def approve(
        self, draft: Proposal, *, event_id: str, reviewer: str, exam_id: str,
    ) -> str:
        """Record an actual independent decision. Never infer it from a passing test."""
        approval = Approval(reviewer=reviewer, exam_id=exam_id)
        if approval.reviewer in {item.contributor for item in draft.examples}:
            raise ConflictError("Review requires an independent person.")
        with self._open() as db:
            skill = standard_proof.verify_sources(db, self.scope, draft)
            standard_proof.verify_exam(db, draft, skill, exam_id)
        response = self.engine.review(
            object_type="skill", object_id=draft.skill_id, skill_version=draft.version,
            **approval.model_dump(), decision="approve", event_id=event_id,
            metadata={"standard": draft.revision},
        )
        return response["review_id"]

    def activate(
        self, draft: Proposal, *, review_id: str, previous: str | None = None,
    ) -> str:
        """Atomically publish only against the revision the caller intended to replace."""
        publication = Publication(review_id=review_id, previous=previous)
        with self._open(write=True) as db:
            return standards.activate(db, self.scope, draft, **publication.model_dump())

    def required_fact(self, **context: Any) -> FactRequirement | None:
        """Look up a role-tested field before fetching any value. No execution or source grant.

        Supply the same request as decide, without facts. Recheck current permissions and
        use expected_revision when submitting the response. No lock survives this call.
        """
        if "facts" in context:
            raise ValueError("Supply only the request context, without facts.")
        request = Request.model_validate({**context, "facts": {}})
        with self._open() as db:
            db.execute("BEGIN")
            return standards.requirement(db, self.scope, request)

    def decide(self, *, expected_revision: str | None = None, **values: Any) -> Decision:
        """Use a fresh run_id for every new task. Retry only identical requests."""
        return self.decide_many([values], expected_revision=expected_revision)[0]

    def decide_many(
        self, items: list[dict[str, Any]], *, expected_revision: str | None = None,
    ) -> list[Decision]:
        """Decide 1–64 jobs in input order. A conflict aborts all new receipts."""
        if not isinstance(items, list) or not 1 <= len(items) <= 64:
            raise ValueError("Supply 1–64 requests.")
        jobs = [Request.model_validate(item) for item in items]
        if len({job.run_id for job in jobs}) != len(jobs):
            raise ValueError("A batch must have distinct run IDs.")
        if expected_revision is not None:
            RevisionKey.model_validate({"revision": expected_revision}, strict=True)
        with self._open(write=True) as db:
            return standards.record_many(db, self.scope, jobs, expected_revision=expected_revision)

    def withdraw_evidence(
        self, evidence: str, *, event_id: str, reviewer: str, reason: str,
    ) -> WithdrawalRecord:
        """Owner only. Permanently reject an execution ID in this workflow, including exams.

        Authenticate the reviewer and verify revocation in the host first. This also
        covers references not yet published. Use fresh evidence for any replacement.
        """
        event = Withdrawal.model_validate({
            "event_id": event_id, "evidence": evidence, "reviewer": reviewer, "reason": reason,
        }, strict=True)
        with self._open(write=True) as db:
            return standard_withdrawals.withdraw(db, self.scope, event)

    def evidence_impact(self, evidence: str) -> EvidenceImpact:
        """Owner audit of published uses in this scope. Latest does not mean currently valid."""
        key = EvidenceKey.model_validate({"evidence": evidence}, strict=True)
        with self._open() as db:
            db.execute("BEGIN")
            return standard_withdrawals.impact(db, self.scope, key.evidence)

    def trace(self, run_id: str) -> dict[str, Any]:
        """Local owner audit. A historical receipt does not authorize execution."""
        key = ReceiptKey(run_id=run_id)
        with self._open() as db:
            return standards.trace(db, self.scope, key.run_id)

    def receipts(
        self, revision: str, *, after: str | None = None, limit: int = 50,
    ) -> ReceiptPage:
        """Owner audit in recording order. Receipts do not prove that anyone acted."""
        query = HistoryQuery(revision=revision, after=after, limit=limit)
        with self._open() as db:
            db.execute("BEGIN")
            return standards.receipts(db, self.scope, query)
