"""Rules for human decisions and version-bound skill publication."""

from server.core.errors import ConflictError
from server.models.review import ReviewCreate
from server.models.skill import SkillRead

PASSING_SCORE = 0.75
WITHDRAWN = {"deprecated", "quarantined"}


def assert_version(skill: SkillRead, expected: str | None) -> None:
    if expected is not None and skill.version != expected:
        raise ConflictError("The skill version has changed.")


def next_version(version: str) -> str:
    prefix, _, patch = version.rpartition(".")
    if not prefix or not patch.isdecimal():
        raise ConflictError("Invalid stored version. Check the migration report.")
    return f"{prefix}.{int(patch) + 1}"


def check_status_change(skill: SkillRead, target: str) -> None:
    if target not in WITHDRAWN:
        raise ConflictError("Only deprecation and quarantine are manual skill status changes.")
    if skill.status == "quarantined" and target != "quarantined":
        raise ConflictError("The skill is quarantined.")
    if skill.status in {"testing", "needs_review"} and target != "quarantined":
        raise ConflictError("A pending exam or review may only be interrupted by quarantine.")


def has_passing_exam(skill: SkillRead) -> bool:
    exam = skill.latest_exam
    return bool(
        exam
        and exam.completed
        and exam.passed
        and exam.skill_version == skill.version
        and exam.evidence_refs
        and exam.score is not None
        and exam.score >= PASSING_SCORE
        and exam.score == skill.exam_score
        and not exam.failures
    )


def review_skill(skill: SkillRead, request: ReviewCreate) -> str:
    assert_version(skill, request.skill_version)
    if request.decision == "quarantine":
        check_status_change(skill, "quarantined")
        return "quarantined"
    if skill.status in WITHDRAWN or skill.status == "testing":
        raise ConflictError("The skill is not available for review.")
    if request.decision == "approve" and not has_passing_exam(skill):
        raise ConflictError("Skill approval requires a passing exam.")
    if skill.status != "needs_review" or not has_passing_exam(skill):
        raise ConflictError("No passing exam is awaiting review.")
    if (
        request.skill_version != skill.version
        or not skill.latest_exam
        or request.exam_id != skill.latest_exam.exam_id
    ):
        raise ConflictError("Review must target the current skill_version and exam_id.")
    return {"approve": "verified", "reject": "failed", "revise": "candidate"}[request.decision]


def check_cognition_change(current: str, target: str, *, superseded: bool) -> None:
    if current == "quarantined" and target != "quarantined":
        raise ConflictError("The cognition is quarantined.")
    if superseded and target not in WITHDRAWN:
        raise ConflictError("Superseded cognition is read-only.")
