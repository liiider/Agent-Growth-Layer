"""Transport-independent operations. Scheduling and model access are explicit host choices."""

from collections.abc import Callable

from server.config import EngineConfig
from server.core.errors import NotFoundError
from server.core.evaluation import evaluate
from server.core.exam_runner import ExamRunner
from server.core.extractor import CognitionExtractor
from server.core.guidance_builder import GuidanceBuilder
from server.core.llm import ChatClient
from server.models.evaluation import EvaluationReport, EvaluationRequest
from server.models.exam import ExamRequest, ExamResponse
from server.models.experience import ExperienceCreate, ExperienceRead
from server.models.feedback import FeedbackCreate, FeedbackCreateResponse
from server.models.guidance import GuidanceRequest, GuidanceResponse
from server.models.review import ReviewCreate, ReviewResponse
from server.models.skill import SkillBuildRequest, SkillRead
from server.storage.exams import ExamRepository
from server.storage.guidance import record_guidance
from server.storage.repositories import (
    CognitionRepository,
    ExperienceRepository,
    FeedbackRepository,
)
from server.storage.reviews import ReviewRepository
from server.storage.skills import SkillRepository
from server.storage.sqlite import initialize_database

Scheduler = Callable[[Callable[[str], None], str], None]


class GrowthCore:
    def __init__(self, config: EngineConfig, client: ChatClient | None = None) -> None:
        self.config = config
        self.url = config.database_url
        self.client = client
        initialize_database(self.url)

    def guide(self, request: GuidanceRequest) -> GuidanceResponse:
        return record_guidance(self.url, request, GuidanceBuilder(self.config).build)

    def extractor(self) -> CognitionExtractor:
        return CognitionExtractor(
            ExperienceRepository(self.url), CognitionRepository(self.url), self.client
        )

    def learn(self, request: ExperienceCreate, schedule: Scheduler | None = None) -> str:
        key, created = ExperienceRepository(self.url).create(request)
        if created:
            extract = self.extractor().extract
            if schedule is None:
                extract(key)
            else:
                schedule(extract, key)
        return key

    def experience(self, key: str) -> ExperienceRead:
        row = ExperienceRepository(self.url).get(key)
        if row is None:
            raise NotFoundError("Experience not found.")
        return row

    def feedback(self, request: FeedbackCreate) -> FeedbackCreateResponse:
        source = self.experience(request.experience_id)
        key = FeedbackRepository(self.url).create(request, source)
        return FeedbackCreateResponse(
            feedback_id=key,
            experience_id=source.id,
            feedback_type=request.feedback_type,
            status="received",
        )

    def build_skill(self, request: SkillBuildRequest) -> SkillRead:
        return SkillRepository(self.url).build_from_cognitions(request)

    def run_exam(self, key: str, request: ExamRequest) -> ExamResponse:
        return ExamRunner(ExamRepository(self.url), self.client).run(key, request)

    def review(self, request: ReviewCreate) -> ReviewResponse:
        return ReviewRepository(self.url).create(request)

    def evaluate(self, request: EvaluationRequest) -> EvaluationReport:
        return evaluate(self.url, request)
