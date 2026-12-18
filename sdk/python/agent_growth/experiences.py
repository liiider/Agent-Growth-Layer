from typing import Any

from agent_growth.http import HttpResource, optional_fields


class ExperiencesClient(HttpResource):
    def create(
        self,
        *,
        agent_id: str,
        domain: str,
        intent: str,
        user_input: str,
        agent_output: str,
        tools_used: list[str] | None = None,
        retrieved_context: list[str] | None = None,
        feedback: str | None = None,
        result_status: str = "unknown",
        risk_level: str | None = None,
        metadata: dict[str, Any] | None = None,
        task_id: str | None = None,
        run_id: str | None = None,
        guidance_id: str | None = None,
        event_id: str | None = None,
        injected_rules: list[dict[str, str]] | None = None,
        execution_refs: list[str] | None = None,
    ) -> dict[str, Any]:
        return self.request(
            "POST",
            "/v1/experiences",
            json={
                "agent_id": agent_id,
                "domain": domain,
                "intent": intent,
                "user_input": user_input,
                "agent_output": agent_output,
                "tools_used": tools_used or [],
                "retrieved_context": retrieved_context or [],
                "feedback": feedback,
                "result_status": result_status,
                **optional_fields(risk_level=risk_level),
                "metadata": metadata or {},
                **optional_fields(
                    task_id=task_id,
                    run_id=run_id,
                    guidance_id=guidance_id,
                    event_id=event_id,
                    injected_rules=injected_rules,
                    execution_refs=execution_refs,
                ),
            },
        )

    def get(self, experience_id: str) -> dict[str, Any]:
        return self.request("GET", f"/v1/experiences/{experience_id}")

    def retry_extraction(
        self, experience_id: str, *, event_id: str | None = None
    ) -> dict[str, Any]:
        return self.request(
            "POST",
            f"/v1/experiences/{experience_id}/extract",
            json=optional_fields(event_id=event_id) or None,
        )
