"""Runtime configuration: the only module that reads environment variables (AGENTS.md, s.6)."""

from decimal import Decimal
from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class LlmCacheMode(StrEnum):
    """How the LLM gateway uses its record/replay cache."""

    OFF = "off"
    READ_ONLY = "read_only"  # replay recorded responses only; fail on a cache miss (CI, evals)
    READ_WRITE = "read_write"  # replay when recorded, otherwise call the model and record


class Settings(BaseSettings):
    """All settings, loaded from the environment and an optional `.env` file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    public_base_url: str = "http://localhost:8080"

    database_url: str = "postgresql+psycopg://starr:starr@localhost:5433/starr"

    storage_backend: str = "local"
    storage_local_root: str = "./storage"
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"

    anthropic_api_key: SecretStr | None = None
    llm_model_extraction: str = "claude-opus-5-5"
    llm_model_reasoning: str = "claude-opus-5-5"
    llm_cache_mode: LlmCacheMode = LlmCacheMode.READ_WRITE
    llm_provider_region: str = "global"
    llm_allowed_regions: str = "global"
    usd_inr_rate: Decimal = Decimal("88.0")

    ocr_languages: str = "eng"

    core_use_mock: bool = True
    core_soap_url: str = "https://d1zpa9eaxy19y4.cloudfront.net/core"
    core_soap_username: str = "sandbox"
    core_soap_password: SecretStr | None = None
    core_timeout_seconds: float = 15.0
    core_mock_url: str = "http://localhost:8090/"

    eval_hook_enabled: bool = False
    eval_hook_max_files: int = Field(default=20, ge=1)
    eval_hook_max_file_mb: int = Field(default=15, ge=1)

    jwt_secret: SecretStr = SecretStr("change-me")
    seed_demo_users: bool = True

    @property
    def allowed_regions(self) -> frozenset[str]:
        """Processing regions the residency guard accepts, parsed from a comma-separated list."""
        return frozenset(r.strip() for r in self.llm_allowed_regions.split(",") if r.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, read once."""
    return Settings()
