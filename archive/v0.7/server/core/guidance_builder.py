"""Assemble bounded, traceable guidance using a single selection snapshot."""

import sqlite3
from collections.abc import Iterable
from typing import Any
from uuid import uuid4

from server.config import EngineConfig
from server.core.prompt import Guidance
from server.core.seed_skills import SeedSkillRepository
from server.core.terms import expression
from server.models.guidance import GuidancePayload, GuidanceRequest, GuidanceResponse
from server.models.seed_skill import SeedSkill
from server.models.tracking import SelectedRule
from server.storage.retrieval import Rule, select


def _payload(rules: list[Rule], seeds: list[SeedSkill]) -> GuidancePayload:
    verified = [r for r in rules if r["status"] == "verified"]
    return GuidancePayload(
        verified_skills=verified,
        candidate_skills=[r for r in rules if r["status"] == "candidate"],
        seed_skills=seeds,
        output_guidance=_unique(
            [
                *(line for r in verified for line in r["output_guidance"]),
                *(line for seed in seeds for line in seed.output_guidance),
            ]
        ),
        tool_policy=_unique(line for seed in seeds for line in seed.tool_policy),
    )


def estimate(payload: GuidancePayload) -> int:
    prompt = Guidance(payload.model_dump()).to_prompt()
    return (len(prompt.encode("utf-8")) + 2) // 3


def _identity(rule: Rule) -> tuple[Any, ...]:
    # Conservative by design: preserve qualifiers, negation, order, exceptions and trust tier.
    return (
        rule["status"],
        rule["name"],
        tuple(rule["instructions"]),
        tuple(rule["constraints"]),
        tuple(rule.get("applies_when", [])),
        tuple(rule.get("output_guidance", [])),
    )


def _deduplicate(rules: list[Rule]) -> list[Rule]:
    unique: dict[tuple[Any, ...], Rule] = {}
    for rule in rules:
        key = _identity(rule)
        existing = unique.get(key)
        if existing is None:
            unique[key] = dict(rule)
        else:
            existing["evidence_refs"] = _unique(
                [*existing["evidence_refs"], *rule["evidence_refs"]]
            )
    return list(unique.values())


class GuidanceBuilder:
    def __init__(self, settings: EngineConfig) -> None:
        self.settings = settings
        self.seeds = SeedSkillRepository(settings.seed_skills_dir)

    def build(
        self, db: sqlite3.Connection, request: GuidanceRequest
    ) -> tuple[GuidanceResponse, dict[str, Any]]:
        settings = self.settings
        seeds = self._select_seed_skills(request)
        message = request.context.get("message")
        query = None
        if settings.retrieval_strategy == "bm25":
            query = expression(message) if isinstance(message, str) else ""
        ranked, filtered, fallback = select(db, request, query, settings.retrieval_limit)
        using_fts = query is not None and fallback is None
        selected: list[Rule] = []
        payload = _payload([], seeds)
        mandatory = used = estimate(payload)
        optional = _deduplicate(ranked)
        filtered["duplicate"] = len(ranked) - len(optional)
        scores = {}
        for rule in optional:
            rank = rule.pop("_rank")
            trial = _payload([*selected, rule], seeds)
            cost = estimate(trial)
            if mandatory > settings.prompt_budget or cost > settings.prompt_budget:
                filtered["budget"] += 1
                continue
            payload = trial
            used = cost
            selected.append(rule)
            if rank is not None:
                scores[rule["id"]] = rank
        response = GuidanceResponse(
            id=f"guide_{uuid4().hex[:12]}",
            task_id=request.task_id,
            run_id=request.run_id,
            policy_version="scoped-bm25-v1" if using_fts else "scoped-recency-v2",
            rules=_selected_rules(
                payload.verified_skills, payload.candidate_skills, seeds, request, using_fts
            ),
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            guidance=payload,
        )
        diagnostics = {
            "strategy": settings.retrieval_strategy,
            "fallback": fallback,
            "ranking": "bm25" if using_fts else "created_at_desc",
            "scores": scores,
            "limit": settings.retrieval_limit,
            "filtered": dict(filtered),
            "estimate_method": "ceil-utf8-bytes-div-3",
            "estimated_tokens": used,
            "budget": settings.prompt_budget,
            "mandatory_over_budget": mandatory > settings.prompt_budget,
        }
        return response, diagnostics

    def _select_seed_skills(self, request: GuidanceRequest) -> list[SeedSkill]:
        skills = self.seeds.list()
        matching = [s for s in skills if request.domain in s.domain]
        general = [s for s in skills if "general" in s.domain and s not in matching]
        return matching + general


def _selected_rules(
    verified: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    seeds: list[SeedSkill],
    request: GuidanceRequest,
    using_fts: bool,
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
                reason=("bm25" if using_fts else "scope_match")
                + ("_exam_passed" if exam else "_unverified"),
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
