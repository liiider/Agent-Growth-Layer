"""Simulated local reviewers only. Never connect this exercise to a real approval chain."""

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns
from uuid import uuid4

from agent_growth import GrowthEngine, StandardBook

from benchmark.protocol import check, hash_value
from scripts.value.decisions import Row
from server.models.standard import Proposal

ROLES = ("intake", "quality")
WORKERS = {"intake": "sim_caseworker", "quality": "sim_inspector"}
CHANGE = "owner_review"


def fresh(out: Path) -> Path:
    folder = out / uuid4().hex
    folder.mkdir(parents=True, exist_ok=False)
    return folder


def elapsed(start: int) -> int:
    return max(1, (perf_counter_ns() - start) // 1000)


@dataclass(frozen=True)
class Workflow:
    name: str
    domain: str
    initial: dict[str, str]

    @property
    def values(self) -> tuple[str, str]:
        first, last = sorted(self.initial)
        return first, last

    @property
    def next_table(self) -> dict[str, str]:
        # Deliberately change exactly one decision to require an owner review.
        return {**self.initial, self.values[1]: CHANGE}

    def open(self, engine: GrowthEngine, *, other: bool = False) -> StandardBook:
        return engine.standards(
            agent_id="sim_team", domain=self.domain, intent=self.name + ("-other" if other else ""),
        )

    def request(self, run: str, value: str | None, role: str = ROLES[0]) -> Row:
        return {
            "actor": WORKERS[role], "role": role, "run_id": run,
            "facts": {"state": value} if value is not None else {},
            "allowed_actions": sorted([*self.initial.values(), CHANGE]),
        }


def plan(name: str, domain: str, spec: Row) -> Workflow:
    mapping = {k: v["action"] for k, v in spec["values"].items()}
    check(len(mapping) == len(set(mapping.values())) == 2
          and CHANGE not in mapping.values(), "Expected two distinct actions")
    return Workflow(name, domain, mapping)


@dataclass(frozen=True)
class Pending:
    draft: Proposal
    exam: str
    review: str

    def witness(self) -> Row:
        return {
            "skill_id": self.draft.skill_id, "version": self.draft.version,
            "revision": self.draft.revision, "exam_id": self.exam, "review_id": self.review,
            "sources": [row.cognition_id for row in self.draft.examples],
            "corrected_runs": [r.origin.run_id for r in self.draft.examples if r.origin],
        }


def simulate_review(
    book: StandardBook, mapping: dict[str, str], ids: list[str], event: str,
) -> Pending:
    """Explicitly fabricated examples, contract tests and reviewer, with no user approval."""
    draft = book.propose(event_id=event + "-draft", cognition_ids=ids, roles=list(ROLES))
    cases = [
        {"value": state, "expected": action,
         "evidence": hash_value(["contract", book.scope.key, event, state, action])}
        for state, action in [*sorted(mapping.items()), (None, None)]
    ]
    exam = book.examine(draft, event_id=event + "-checks", cases=cases)
    check(exam["passed"] and exam["new_status"] == "needs_review", "Contract failed")
    review = book.approve(
        draft, reviewer="sim_owner", exam_id=exam["exam_id"], event_id=event + "-approval",
    )
    return Pending(draft, exam["exam_id"], review)


def seed(book: StandardBook, flow: Workflow) -> Pending:
    ids = []
    for actor, state in zip(("sim_a", "sim_b"), flow.values, strict=True):
        ids.append(book.contribute(
            contributor=actor, event_id="example-" + actor, field="state", value=state,
            observed="unresolved", correction=flow.initial[state],
            evidence=hash_value(["example", actor, book.scope.key, state, flow.initial[state]]),
        ))
    return simulate_review(book, flow.initial, ids, "first")


def next_version(book: StandardBook, flow: Workflow, first: Pending, request: Row) -> Pending:
    changed = book.correct(
        event_id="worker-fix", request=request, correction=CHANGE,
        evidence=hash_value(["amended", book.scope.key, request["run_id"], CHANGE]),
    )
    refs = [first.draft.examples[0].cognition_id, changed]
    return simulate_review(book, flow.next_table, refs, "next")


def withdraw(book: StandardBook, published: Pending) -> None:
    book.engine.review(
        event_id="withdraw-" + published.draft.skill_id, decision="quarantine",
        reviewer="sim_owner", object_type="skill", object_id=published.draft.skill_id,
        skill_version=published.draft.version, notes="End of isolated workflow simulation",
    )
