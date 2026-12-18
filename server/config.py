from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict


def seed_directory() -> Path:
    package = Path(__file__).resolve().parent
    packaged = package / "_seeds"
    return packaged if packaged.is_dir() else package.parent / "templates" / "seed_skills"


class EngineConfig(BaseSettings):
    """Options shared by the HTTP adapter and explicit offline configuration."""

    database_url: str = "sqlite:///./data/agent_growth_layer.db"
    seed_skills_dir: Path = Field(default_factory=seed_directory)
    retrieval_strategy: Literal["recency", "bm25"] = "recency"
    retrieval_limit: int = Field(default=10, ge=1, le=100)
    prompt_budget: int = Field(default=2048, ge=1, le=100_000)


class OfflineSettings(EngineConfig):
    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


class Settings(EngineConfig):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AGL_")

    audit_token: str = Field(default="", repr=False)
    llm_provider: str = "deterministic"
    llm_base_url: str = ""
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    llm_timeout_seconds: float = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
