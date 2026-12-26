from __future__ import annotations

from typing import Any

from agent_growth.http import HttpResource, optional_fields


class AuditClient(HttpResource):
    def evaluate(
        self, *, agent_id: str, domain: str, intent: str, groups: dict[str, list[str]]
    ) -> dict[str, Any]:
        return self.request(
            "POST",
            "/v1/evaluate",
            json={"agent_id": agent_id, "domain": domain, "intent": intent, "groups": groups},
        )

    def get(
        self,
        object_type: str,
        object_id: str,
        *,
        agent_id: str | None = None,
        domain: str | None = None,
        intent: str | None = None,
        version: str | None = None,
    ) -> dict[str, Any]:
        params = optional_fields(agent_id=agent_id, domain=domain, intent=intent, version=version)
        return self.request("GET", f"/v1/audit/{object_type}/{object_id}", params=params or None)

    def summary(self, *, agent_id: str, domain: str, intent: str) -> dict[str, Any]:
        return self.request(
            "GET",
            "/v1/audit/summary",
            params={
                "agent_id": agent_id,
                "domain": domain,
                "intent": intent,
            },
        )

    def migrations(self, *, agent_id: str, domain: str, intent: str) -> list[dict[str, Any]]:
        return self.request(
            "GET",
            "/v1/audit/migrations",
            params={"agent_id": agent_id, "domain": domain, "intent": intent},
        )

    def version(self, skill_id: str, version: str) -> dict[str, Any]:
        return self.request("GET", f"/v1/skills/{skill_id}/versions/{version}")

    def exam_evidence(self, skill_id: str, exam_id: str) -> dict[str, Any]:
        return self.request("GET", f"/v1/skills/{skill_id}/exams/{exam_id}/evidence")

    def feedback(
        self,
        feedback_id: str,
        *,
        agent_id: str,
        domain: str,
        intent: str,
    ) -> dict[str, Any]:
        return self.request(
            "GET",
            f"/v1/feedback/{feedback_id}",
            params={
                "agent_id": agent_id,
                "domain": domain,
                "intent": intent,
            },
        )
