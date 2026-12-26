import json

from pydantic import ValidationError

from server.core.llm import ChatClient
from server.models.cognition import CognitionCandidate, Weight
from server.models.experience import ExperienceRead
from server.storage.repositories import CognitionRepository, ExperienceRepository

COGNITION_TYPES = {
    "fact",
    "preference",
    "rule",
    "procedure",
    "constraint",
    "error_pattern",
    "tool_usage",
    "communication_style",
    "decision_pattern",
    "negative_example",
}


class CognitionExtractor:
    def __init__(
        self,
        experience_repository: ExperienceRepository,
        cognition_repository: CognitionRepository,
        chat_client: ChatClient | None = None,
    ) -> None:
        self.experience_repository = experience_repository
        self.cognition_repository = cognition_repository
        self.chat_client = chat_client

    def extract(self, experience_id: str) -> None:
        experience = self.experience_repository.get(experience_id)
        if experience is None:
            return

        self.experience_repository.set_extraction_status(experience_id, "processing")
        try:
            candidate = self._build_candidate(experience)
            self.cognition_repository.create_from_experience(
                experience=experience,
                candidate=candidate,
            )
            self.experience_repository.set_extraction_status(experience_id, "succeeded")
        except Exception:
            self.experience_repository.set_extraction_status(experience_id, "failed")
            raise

    def _build_candidate(self, experience: ExperienceRead) -> CognitionCandidate:
        if self.chat_client is not None:
            return self._build_candidate_with_llm(experience, self.chat_client)
        return _build_deterministic_candidate(experience)

    def _build_candidate_with_llm(
        self, experience: ExperienceRead, client: ChatClient
    ) -> CognitionCandidate:
        payload = client.complete_json(
            [
                {
                    "role": "system",
                    "content": (
                        "Extract one reusable Agent Growth Layer cognition from an agent "
                        "experience. Return only json with keys: type, content, "
                        "confidence, weight. "
                        "type must be one of: fact, preference, rule, procedure, constraint, "
                        "error_pattern, tool_usage, communication_style, decision_pattern, "
                        "negative_example. weight must be one of: low, medium, high. "
                        'Example json: {"type":"rule","content":"Check order status '
                        'before answering refund questions.","confidence":0.8,'
                        '"weight":"medium"}'
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(experience.model_dump(), ensure_ascii=False),
                },
            ]
        )
        try:
            return CognitionCandidate.model_validate(_normalize_candidate_payload(payload))
        except ValidationError as exc:
            raise RuntimeError(
                "LLM cognition extraction response failed schema validation."
            ) from exc


def _build_deterministic_candidate(experience: ExperienceRead) -> CognitionCandidate:
    source = experience.feedback or experience.agent_output
    content = source.strip()
    if not content.endswith("."):
        content = f"{content}."

    if experience.result_status in {"corrected", "failed"}:
        cognition_type = "error_pattern"
        confidence = 0.78
    else:
        cognition_type = "rule"
        confidence = 0.66

    return CognitionCandidate(
        type=cognition_type,
        content=content,
        confidence=confidence,
        weight=_weight_from_risk(experience.risk_level),
    )


def _weight_from_risk(risk_level: str) -> Weight:
    if risk_level == "high":
        return "high"
    if risk_level == "medium":
        return "medium"
    return "low"


def _normalize_candidate_payload(payload: dict[str, object]) -> dict[str, object]:
    normalized = dict(payload)
    cognition_type = normalized.get("type")
    if not isinstance(cognition_type, str) or cognition_type not in COGNITION_TYPES:
        normalized["type"] = "rule"
    normalized["confidence"] = _normalize_confidence(normalized.get("confidence"))
    normalized["weight"] = _normalize_weight(normalized.get("weight"))
    return normalized


def _normalize_confidence(value: object) -> float:
    if not isinstance(value, (float, str, int)):
        return 0.7
    try:
        confidence = float(value)
    except (TypeError, ValueError):
        return 0.7
    return max(0.0, min(1.0, confidence))


def _normalize_weight(value: object) -> str:
    if isinstance(value, str) and value in {"low", "medium", "high"}:
        return value
    if not isinstance(value, (float, str, int)):
        return "medium"
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return "medium"
    if numeric >= 0.75:
        return "high"
    if numeric >= 0.4:
        return "medium"
    return "low"
