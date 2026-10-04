"""Application configuration, read from environment variables and `.env`.

`.env` is looked up in the current directory and at the repo root, so the API works whether
it is started from `apps/api` (the Makefile does this) or from the repo root.
"""

from functools import lru_cache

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
