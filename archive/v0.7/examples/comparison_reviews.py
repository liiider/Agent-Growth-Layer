"""Offline role handoff. All decisions and the later exception are simulated."""

import json
from hashlib import sha256
from typing import Any

from agent_growth.comparison_review import ComparisonQuestion, schedule_comparisons
from agent_growth.comparisons import index_comparisons

SCOPE = {"workflow": "outbound", "revision": sha256(b"example-shipment-dates-v1").hexdigest()}


def case(key: str, role: str, due: str, arrival: str) -> dict[str, Any]:
    return {**SCOPE, "run_id": key, "role": role, "signs": {"due": due, "arrival": arrival}}


def example() -> dict[str, Any]:
    warehouse = [
        case("old-1", "warehouse", "lt", "lt"), case("old-2", "warehouse", "gt", "lt"),
        case("old-3", "warehouse", "lt", "gt"), case("old-4", "warehouse", "gt", "gt"),
        case("old-5", "warehouse", "lt", "gt"), case("old-6", "warehouse", "gt", "gt"),
        case("old-7", "warehouse", "lt", "lt"), case("old-8", "warehouse", "gt", "lt"),
    ]
    dispatch = [case("dock-1", "dispatch", "lt", "gt"), case("dock-2", "dispatch", "gt", "lt")]
    rows = warehouse + dispatch
    schedule = schedule_comparisons(rows, limit=7)
    alone = schedule_comparisons(dispatch, limit=7)
    # A real host must obtain verified outcomes independently of the proposal.
    verified = {"old-1": "left", "old-2": "right", "old-3": "left", "old-4": "right",
                "old-5": "left", "old-6": "right", "old-7": "left", "old-8": "right",
                "dock-1": "left", "dock-2": "right"}

    def confirm(questions: tuple[ComparisonQuestion, ...]):
        return [q.answer(verified[q.run_id]) for q in questions]

    lessons = confirm(schedule.teaching)
    exams = confirm(schedule.exams(rows, lessons))
    initial, = schedule.assess(rows, lessons, exams)
    check, defer = [
        case("new-1", "dispatch", "lt", "gt"), case("new-2", "dispatch", "eq", "gt"),
    ]
    proposal = initial.proposal
    # An unused record now has independently verified evidence of a different choice.
    used = {q.run_id for q in lessons + exams}
    disputed = next(k for k in verified if k not in used)
    correction = "right" if verified[disputed] == "left" else "left"
    revised, = schedule.assess(rows, lessons, exams, known=[
        {"run_id": disputed, "winner": correction},
    ])
    index = index_comparisons([check, defer])
    impact = index.compare(before=proposal, after=None)
    return {
        "simulation": True, "requested": schedule.reserved,
        "training": len(lessons), "assessed": len(exams),
        "eligible_alone": [role for v in alone.assess(dispatch, [], []) for role in v.roles],
        "roles": list(initial.roles),
        "matched": proposal.preview(**SCOPE, signs=check["signs"]),
        "uncertain": proposal.preview(**SCOPE, signs=defer["signs"]),
        "after_conflict": list(revised.roles), "conflicts": len(revised.conflicts),
        "recheck": [c.run_id for c in impact.changes],
    }


if __name__ == "__main__":
    print(json.dumps(example(), sort_keys=True))
