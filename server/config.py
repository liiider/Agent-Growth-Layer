from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="AGL_")

    database_url: str = "sqlite:///./data/agent_growth_layer.db"
    seed_skills_dir: Path = Field(default=Path("./templates/seed_skills"))
    audit_token: str = Field(default="", repr=False)
    llm_provider: str = "deterministic"
    llm_base_url: str = ""
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    llm_timeout_seconds: float = 30
    retrieval_strategy: Literal["recency", "bm25"] = "recency"
    retrieval_limit: int = Field(default=10, ge=1, le=100)
    prompt_budget: int = Field(default=2048, ge=1, le=100_000)


@lru_cache
def get_settings() -> Settings:
    return Settings()
