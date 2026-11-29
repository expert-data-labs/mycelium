"""Application configuration, read from environment variables and `.env`.

`.env` is looked up in the current directory and at the repo root, so the API works whether
it is started from `apps/api` (the Makefile does this) or from the repo root.
"""

from functools import lru_cache
from uuid import UUID

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # psycopg 3 driver: the same URL works for the async app engine and sync Alembic.
    database_url: str = "postgresql+psycopg://mycelium:mycelium@localhost:5432/mycelium"
    db_health_timeout_seconds: float = 2.0

    # v1 is single-user: every request acts as this owner (seeded by migration 0002).
    default_user_id: UUID = UUID("00000000-0000-0000-0000-000000000001")

    # LLM (LiteLLM model strings: "<provider>/<model-id>"). Provider API keys such as
    # GEMINI_API_KEY and GROQ_API_KEY are read by LiteLLM straight from the environment.
    chat_model: str = "gemini/gemini-3.8-flash"
    # Tried only when chat_model fails before producing any text (ADR 0003). Empty = no fallback.
    chat_fallback_model: str = "groq/llama-3.3-70b-versatile"
    llm_timeout_seconds: float = 60.0
    # M2 sends this many recent messages of the node as history. M3 replaces this with the
    # context builder and a token budget.
    chat_history_messages: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
