from uuid import uuid4

from server.core.llm import ChatClient
from server.models.imported_skill import ImportedSkill, PromptImportRequest
from server.storage.repositories import ImportedSkillRepository


class PromptImporter:
    def __init__(
        self,
        imported_skill_repository: ImportedSkillRepository,
        chat_client: ChatClient | None = None,
    ) -> None:
        self.imported_skill_repository = imported_skill_repository
        self.chat_client = chat_client

    def import_prompt(self, request: PromptImportRequest) -> ImportedSkill:
        replay = self.imported_skill_repository.replay(request)
        if replay is not None:
            return replay
        import_id = f"prompt_import_{uuid4().hex[:12]}"
        if self.chat_client is not None:
            skill = self._import_prompt_with_llm(request, import_id, self.chat_client)
            return self.imported_skill_repository.create(request, skill, import_id=import_id)

        skill = ImportedSkill(
            id=f"skill_imported_{uuid4().hex[:12]}",
            name=_skill_name(request.intent),
            status="candidate",
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            procedure=_extract_procedure(request.prompt),
            constraints=_extract_constraints(request.prompt),
            evidence_refs=[import_id],
            weight="medium",
            confidence=0.7,
        )
        return self.imported_skill_repository.create(request, skill, import_id=import_id)

    def _import_prompt_with_llm(
        self,
        request: PromptImportRequest,
        import_id: str,
        client: ChatClient,
    ) -> ImportedSkill:
        payload = client.complete_json(
            [
                {
                    "role": "system",
                    "content": (
                        "Convert a developer prompt into one reusable Agent Growth Layer skill. "
                        "Return json with keys: name, procedure, constraints, confidence, weight. "
                        "procedure and constraints must be string arrays. weight must be one of: "
                        'low, medium, high. Example json: {"name":"Refund Guardrails",'
                        '"procedure":["Check order status"],"constraints":["Never promise '
                        'approval"],"confidence":0.8,"weight":"medium"}'
                    ),
                },
                {"role": "user", "content": request.model_dump_json()},
            ]
        )
        return ImportedSkill(
            id=f"skill_imported_{uuid4().hex[:12]}",
            name=str(payload.get("name") or _skill_name(request.intent)),
            status="candidate",
            agent_id=request.agent_id,
            domain=request.domain,
            intent=request.intent,
            procedure=_string_list(payload.get("procedure")) or _extract_procedure(request.prompt),
            constraints=_string_list(payload.get("constraints")),
            evidence_refs=[import_id],
            weight=_normalize_weight(payload.get("weight")),
            confidence=_normalize_confidence(payload.get("confidence")),
        )


def _skill_name(intent: str) -> str:
    words = intent.replace("_", " ").strip().title()
    return f"Imported {words} Skill" if words else "Imported Prompt Skill"


def _extract_procedure(prompt: str) -> list[str]:
    sentences = _sentences(prompt)
    procedures = [
        _normalize_instruction(sentence)
        for sentence in sentences
        if sentence.lower().startswith(("always ", "check ", "retrieve ", "first "))
    ]
    return procedures or [_normalize_instruction(sentences[0] if sentences else prompt)]


def _extract_constraints(prompt: str) -> list[str]:
    sentences = _sentences(prompt)
    constraints = [
        _normalize_instruction(sentence)
        for sentence in sentences
        if sentence.lower().startswith(("never ", "do not ", "don't "))
    ]
    return constraints


def _sentences(prompt: str) -> list[str]:
    normalized = prompt.replace("\n", " ").strip()
    return [sentence.strip() for sentence in normalized.split(".") if sentence.strip()]


def _normalize_instruction(sentence: str) -> str:
    sentence = sentence.strip()
    if sentence.lower().startswith("always "):
        sentence = sentence[7:]
    if not sentence:
        return sentence
    return f"{sentence[0].upper()}{sentence[1:]}"


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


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
