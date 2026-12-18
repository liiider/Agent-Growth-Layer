from collections.abc import Iterable
from typing import Any
from uuid import uuid4

from server.core.seed_skills import SeedSkillRepository
from server.models.guidance import GuidancePayload, GuidanceRequest, GuidanceResponse
from server.models.seed_skill import SeedSkill
from server.models.tracking import SelectedRule
from server.storage.repositories import (
    CognitionRepository,
    ImportedSkillRepository,
)
from server.storage.skills import SkillRepository


class GuidanceBuilder:
    def __init__(
        self,
        seed_skill_repository: SeedSkillRepository,
        cognition_repository: CognitionRepository | None = None,
        imported_skill_repository: ImportedSkillRepository | None = None,
        skill_repository: SkillRepository | None = None,
    ) -> None:
        self.seed_skill_repository = seed_skill_repository
        self.cognition_repository = cognition_repository
        self.imported_skill_repository = imported_skill_repository
        self.skill_repository = skill_repository

    def build(self, request: GuidanceRequest) -> GuidanceResponse:
        seed_skills = self._select_seed_skills(request)
        verified_skills = self._select_verified_skills(request)
        candidate_skills = self._select_candidate_guidance(request)
        output_guidance = _unique(
            [
                *(line for skill in verified_skills for line in skill["output_guidance"]),
                *self._merge_output_guidance(seed_skills),
            ]
        )
        tool_policy = self._merge_tool_policy(seed_skills)

        return GuidanceResponse(
            id=f"guide_{uuid4().hex[:12]}",
            task_id=request.task_id,
            run_id=request.run_id,
            policy_version="scoped-recency-v1",
            rules=_selected_rules(verified_skills, candidate_skills, seed_skills, request),
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            guidance=GuidancePayload(
                verified_skills=verified_skills,
                candidate_skills=candidate_skills,
                seed_skills=seed_skills,
                output_guidance=output_guidance,
                tool_policy=tool_policy,
            ),
        )

    @staticmethod
    def _merge_output_guidance(seed_skills: list[SeedSkill]) -> list[str]:
        return _unique(item for skill in seed_skills for item in skill.output_guidance)

    @staticmethod
    def _merge_tool_policy(seed_skills: list[SeedSkill]) -> list[str]:
        return _unique(item for skill in seed_skills for item in skill.tool_policy)

    def _select_seed_skills(self, request: GuidanceRequest) -> list[SeedSkill]:
        skills = self.seed_skill_repository.list()
        domain_matches = [skill for skill in skills if request.domain in skill.domain]
        general_matches = [
            skill for skill in skills if "general" in skill.domain and skill not in domain_matches
        ]
        return domain_matches + general_matches

    def _select_candidate_guidance(self, request: GuidanceRequest) -> list[dict[str, Any]]:
        if self.cognition_repository is None or request.risk_level == "high":
            return []

        cognitions = self.cognition_repository.list(
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            status="candidate",
            limit=10,
            for_guidance=True,
        )
        candidates = [
            {
                "id": cognition.id,
                "version": "1",
                "name": _candidate_name(cognition.content),
                "status": cognition.status,
                "weight": "low" if cognition.risk_level == "medium" else cognition.weight,
                "confidence": cognition.confidence,
                "instructions": [cognition.content],
                "constraints": [cognition.content]
                if cognition.type in {"constraint", "error_pattern"}
                else [],
                "evidence_refs": cognition.evidence_refs,
            }
            for cognition in cognitions
            if cognition.evidence_refs and cognition.risk_level != "high"
        ]
        candidates.extend(self._select_imported_skill_guidance(request))
        return candidates

    def _select_imported_skill_guidance(self, request: GuidanceRequest) -> list[dict[str, Any]]:
        if self.imported_skill_repository is None:
            return []

        imported_skills = self.imported_skill_repository.list_candidates(
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            limit=10,
        )
        return [
            {
                "id": skill.id,
                "version": "1",
                "name": skill.name,
                "status": skill.status,
                "weight": skill.weight,
                "confidence": skill.confidence,
                "instructions": skill.procedure,
                "constraints": skill.constraints,
                "evidence_refs": skill.evidence_refs,
            }
            for skill in imported_skills
            if skill.evidence_refs
        ]

    def _select_verified_skills(self, request: GuidanceRequest) -> list[dict[str, Any]]:
        if self.skill_repository is None:
            return []

        skills = self.skill_repository.list(
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            status="verified",
            limit=10,
            for_guidance=True,
        )
        return [
            {
                "id": skill.id,
                "version": skill.version,
                "name": skill.name,
                "status": skill.status,
                "exam_score": skill.exam_score,
                "output_guidance": skill.output_guidance,
                "instructions": skill.procedure,
                "constraints": skill.constraints,
                "evidence_refs": skill.evidence_refs,
                "latest_exam": skill.latest_exam.model_dump(exclude={"reviewer"})
                if skill.latest_exam
                else None,
            }
            for skill in skills
        ]


def _selected_rules(
    verified: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    seeds: list[SeedSkill],
    request: GuidanceRequest,
) -> list[SelectedRule]:
    rules = []
    for skill in verified + candidates:
        exam = skill.get("latest_exam") or {}
        rules.append(
            SelectedRule(
                id=skill["id"],
                version=skill["version"],
                layer=skill["status"],
                position=len(rules),
                reason="scope_match_exam_passed" if exam else "scope_match_unverified",
                evidence_refs=skill["evidence_refs"],
                exam_id=exam.get("exam_id"),
            )
        )
    for seed in seeds:
        rules.append(
            SelectedRule(
                id=seed.id,
                version=seed.version,
                layer="seed",
                position=len(rules),
                reason="domain_seed" if request.domain in seed.domain else "general_seed",
            )
        )
    return rules


def _unique(items: Iterable[str]) -> list[str]:
    values: list[str] = []
    for item in items:
        if item not in values:
            values.append(item)
    return values


def _candidate_name(content: str) -> str:
    normalized = content.strip().rstrip(".")
    if len(normalized) <= 64:
        return normalized
    return f"{normalized[:61]}..."
