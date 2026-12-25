"""Runtime configuration: the only module that reads environment variables (AGENTS.md, s.6).

On a server the secrets are files instead, one per secret and named like its setting
(`gemini_api_key`), in the folder where Docker puts what a container is given. An environment
variable shows up in `docker inspect` and in every child process; a file does not.
"""

from decimal import Decimal
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRETS_DIR = Path("/run/secrets")


class LlmCacheMode(StrEnum):
    """How the LLM gateway uses its record/replay cache."""

    OFF = "off"
    READ_ONLY = "read_only"  # replay recorded responses only; fail on a cache miss (CI, evals)
    READ_WRITE = "read_write"  # replay when recorded, otherwise call the model and record


class Settings(BaseSettings):
    """All settings, from the environment, an optional `.env` file and the secrets folder."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        secrets_dir=SECRETS_DIR if SECRETS_DIR.is_dir() else None,  # else it warns at every start
        extra="ignore",
    )

    log_level: str = "INFO"
    public_base_url: str = "http://localhost:8080"

    database_url: str = "postgresql+psycopg://starr:starr@localhost:15432/starr"

    storage_local_root: str = "./storage"  # claim files and page images
    # With less than this free on that disk, no claim is taken in and those that wait are not begun.
    storage_keep_free_mb: int = Field(default=2048, ge=0)

    # LLM routes (ADR-0008): which provider:model answers each task. The first entry is the
    # primary; further comma-separated entries are fallbacks, tried in order. Defaults: Gemini
    # 3.5 Flash-Lite classifies and reads pages and places bill lines, Gemini 4 Neon re-reads
    # pages that failed a check and interprets clauses, Gemini Helium answers the chat; each task
    # falls back to a neighbouring model.
    llm_route_classify_page: str = "gemini:gemini-3.5-flash-lite,gemini:gemini-helium"
    llm_route_extract_page: str = "gemini:gemini-3.5-flash-lite,gemini:gemini-helium"
    llm_route_reread_page: str = "gemini:gemini-4-neon,gemini:gemini-helium"
    llm_route_read_hindi: str = "gemini:gemini-helium,gemini:gemini-4-neon"
    llm_route_categorise_lines: str = "gemini:gemini-3.5-flash-lite,gemini:gemini-helium"
    llm_route_interpret_clause: str = "gemini:gemini-4-neon,gemini:gemini-helium"
    llm_route_chat: str = "gemini:gemini-helium,gemini:gemini-3.5-flash-lite"
    llm_fallback_route: str = ""  # appended to every route: the last resort, e.g. another provider
    # What each model on a route gets for one answer, its retry included. The slowest of 561 answers
    # took 12 s; a model that hangs costs a claim this long before the next one is asked.
    llm_timeout_seconds: float = Field(default=45.0, gt=0)
    # LLM provider accounts: keys, and where each account processes data (ADR-0004).
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    # Declares that the key's Google project has billing on. On the free tier Google may use
    # prompts and responses to improve its products, so the gateway refuses Gemini without it.
    gemini_paid_tier: bool = False
    anthropic_api_key: SecretStr | None = None
    llm_region_openai: str = "global"
    llm_region_gemini: str = "global"
    llm_region_anthropic: str = "global"
    llm_allowed_regions: str = "global"
    llm_cache_mode: LlmCacheMode = LlmCacheMode.READ_WRITE
    usd_inr_rate: Decimal = Decimal("88.0")

    ocr_languages: str = "eng"

    rulesets_dir: str = "./rulesets"  # plan rulesets, wording table, Hindi words; read at start-up

    core_use_mock: bool = True
    core_soap_url: str = "https://d1zpa9eaxy19y4.cloudfront.net/core"
    core_soap_username: str = "sandbox"
    core_soap_password: SecretStr | None = None
    core_timeout_seconds: float = 15.0
    core_mock_url: str = "http://localhost:8090/"

    # false: no model calls at all (free; local smoke tests, kill switch): OCR reads the pages,
    # the wording table places bill lines, and officers settle whatever is left
    extract_with_model: bool = True
    worker_concurrency: int = Field(default=2, ge=1)  # claims processed at once per worker
    worker_page_concurrency: int = Field(default=4, ge=1)  # pages worked on at once per claim
    worker_poll_seconds: float = Field(default=1.0, gt=0)

    claim_max_files: int = Field(default=20, ge=1)  # uploads and the eval hook
    claim_max_file_mb: int = Field(default=15, ge=1)

    eval_hook_enabled: bool = False

    seed_demo_users: bool = False  # creates the accounts whose passwords are in the README
    # An officer who departs from the draft may not pay more than this; a supervisor may.
    officer_limit_inr: Decimal = Field(default=Decimal(100000), ge=0)
    turnaround_target_days: int = Field(default=4, ge=1)  # from receipt to decision
    # What one person may ask the chat in 24 hours: every question is a paid model call. 0: no chat.
    chat_questions_per_day: int = Field(default=40, ge=0)

    @property
    def allowed_regions(self) -> frozenset[str]:
        """Processing regions the residency guard accepts, parsed from a comma-separated list."""
        return frozenset(r.strip() for r in self.llm_allowed_regions.split(",") if r.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, read once."""
    return Settings()
