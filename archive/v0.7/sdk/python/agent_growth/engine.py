"""Local, deterministic SDK. An engine is bound to exactly one SQLite file."""

import math
from pathlib import Path
from typing import Any, Literal, TypeVar

from agent_growth.confirmations import EvidenceInbox
from agent_growth.context import ContextWorkspace
from agent_growth.standards import StandardBook

from server.config import OfflineSettings
from server.core.engine import GrowthCore
from server.core.live_context import Reader
from server.core.prompt import Guidance
from server.models.context import Member
from server.models.evaluation import EvaluationRequest
from server.models.exam import ExamRequest
from server.models.experience import ExperienceCreate
from server.models.feedback import FeedbackCreate
from server.models.guidance import GuidanceRequest
from server.models.review import ReviewCreate
from server.models.skill import SkillBuildRequest
from server.models.standard import Scope
from server.models.tracking import EventRequest
from server.storage.audit import AuditRepository
from server.storage.sqlite import busy_timeout

Record = dict[str, Any]
Write = TypeVar("Write", bound=EventRequest)


def _write(model: type[Write], values: Record) -> Write:
    request = model.model_validate(values)
    if not request.event_id and not getattr(request, "run_id", None):
        raise ValueError("Supply a stable event_id or linked run_id to allow safe retries.")
    return request


class GrowthEngine:
    """The timeout bounds each SQLite lock wait. No .env, host hooks or model calls."""

    def __init__(
        self,
        database: Path | str,
        *,
        retrieval_strategy: Literal["recency", "bm25"] = "recency",
        retrieval_limit: int = 10,
        prompt_budget: int = 2048,
        timeout: float = 5.0,
    ) -> None:
        if not math.isfinite(timeout) or not 0 < timeout <= 300:
            raise ValueError("timeout must be positive and at most 300 seconds.")
        if not str(database).strip() or str(database) == ":memory:" or Path(database).is_dir():
            raise ValueError("Specify a persistent SQLite database file.")
        self.database = Path(database).resolve()
        self.timeout = timeout
        config = OfflineSettings(
            database_url=f"sqlite:///{self.database}",
            retrieval_strategy=retrieval_strategy,
            retrieval_limit=retrieval_limit,
            prompt_budget=prompt_budget,
        )
        with busy_timeout(timeout):
            self._core = GrowthCore(config)

    def context(self, *, reader: Reader | None = None, **grant: Any) -> ContextWorkspace:
        """Create a context session using permissions issued by the trusted embedding host."""
        return ContextWorkspace(self.database, self.timeout, Member.model_validate(grant), reader)

    def standards(self, *, agent_id: str, domain: str, intent: str) -> StandardBook:
        """Opt into a local, role-scoped decision table in this project."""
        return StandardBook(self, Scope(agent_id=agent_id, domain=domain, intent=intent))

    def confirmations(self, *, agent_id: str, domain: str, intent: str) -> EvidenceInbox:
        """Opt into reviewed feedback about a host's authorized source lists."""
        return EvidenceInbox(self, Scope(agent_id=agent_id, domain=domain, intent=intent))

    def guide(self, **values: Any) -> Guidance:
        with busy_timeout(self.timeout):
            response = self._core.guide(GuidanceRequest.model_validate(values))
            return Guidance.from_response(response.model_dump(mode="json"))

    def learn(self, **values: Any) -> Record:
        with busy_timeout(self.timeout):
            key = self._core.learn(_write(ExperienceCreate, values))
            record = self._core.experience(key)
            return {
                "experience_id": key,
                "extraction_status": record.extraction_status,
                "cognition_ids": record.cognition_ids,
            }

    def evaluate(self, **values: Any) -> Record:
        """Compare recorded run groups in this scope without executing an agent."""
        with busy_timeout(self.timeout):
            report = self._core.evaluate(EvaluationRequest.model_validate(values))
            return report.model_dump(mode="json")

    def build_skill(self, **values: Any) -> Record:
        with busy_timeout(self.timeout):
            return self._core.build_skill(_write(SkillBuildRequest, values)).model_dump(mode="json")

    def run_exam(self, skill_id: str, **values: Any) -> Record:
        with busy_timeout(self.timeout):
            result = self._core.run_exam(skill_id, _write(ExamRequest, values))
            return result.model_dump(mode="json")

    def review(self, **values: Any) -> Record:
        with busy_timeout(self.timeout):
            return self._core.review(_write(ReviewCreate, values)).model_dump(mode="json")

    def feedback(self, **values: Any) -> Record:
        with busy_timeout(self.timeout):
            return self._core.feedback(_write(FeedbackCreate, values)).model_dump(mode="json")

    def evidence(
        self,
        kind: str,
        key: str,
        *,
        agent_id: str,
        domain: str,
        intent: str,
        version: str | None = None,
    ) -> Record:
        if version is not None and kind != "skill":
            raise ValueError("Only skill audits accept version.")
        with busy_timeout(self.timeout):
            trace = AuditRepository(self._core.url).trace(
                kind, key, (agent_id, domain, intent), version
            )
            return trace.model_dump(mode="json")
