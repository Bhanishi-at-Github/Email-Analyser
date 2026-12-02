"""Application configuration loaded from environment variables."""

from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.constants import ACTION_ITEMS_PROMPT_VERSION, EMAIL_CLASSIFIER_PROMPT_VERSION

_ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
_BACKEND_ENV = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Runtime settings for the API. Secrets must come from the environment."""

    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), str(_BACKEND_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    app_name: str = "ai-email-intelligence"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = Field(default="replace-with-long-random-local-secret")

    database_url: str = (
        "postgresql+psycopg://emailapp:emailapp_local_password"
        "@localhost:5432/email_intelligence"
    )
    redis_url: str = "redis://localhost:6379/0"

    email_provider: str = "zoho_imap"
    imap_host: str = ""
    imap_port: int = 993
    imap_username: str = ""
    imap_password: str = ""
    imap_use_ssl: bool = True
    imap_folder: str = "INBOX"
    mailbox_address: str = ""

    imap_backfill_start_date: date = date(2026, 9, 1)
    imap_backfill_batch_size: int = 50
    imap_sync_batch_size: int = 20
    imap_poll_interval_seconds: int = 300

    ai_provider: str = "mock"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com"
    groq_model: str = "openai/gpt-oss-20b"

    ai_timeout_seconds: float = Field(
        default=45.0,
        validation_alias=AliasChoices(
            "ai_timeout_seconds",
            "AI_TIMEOUT_SECONDS",
            "AI_TIMEOUT",
        ),
    )
    ai_max_retries: int = 3
    ai_retry_backoff_seconds: float = 1.0
    ai_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    ai_email_prompt_version: str = EMAIL_CLASSIFIER_PROMPT_VERSION
    ai_thread_prompt_version: str = "thread-intelligence-v1"
    ai_action_prompt_version: str = ACTION_ITEMS_PROMPT_VERSION
    ai_batch_size: int = 25
    ai_batch_delay_seconds: float = 0.35
    # Keep at 1 for Groq rate-limit safety (sequential processing).
    ai_batch_concurrency: int = 1

    enable_email_sending: bool = False
    enable_email_modifications: bool = False

    classification_confidence_review_threshold: float = 0.90


@lru_cache
def get_settings() -> Settings:
    return Settings()
