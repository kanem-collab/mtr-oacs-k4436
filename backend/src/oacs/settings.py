"""Application settings, read from environment variables prefixed with ``OACS_``."""

from enum import StrEnum
from functools import lru_cache

from pydantic import PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OACS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    log_json: bool = True

    database_url: SecretStr = SecretStr(
        str(PostgresDsn("postgresql+asyncpg://oacs:oacs@localhost:5432/oacs"))
    )
    database_pool_size: int = 5
    database_max_overflow: int = 10

    cors_origins: list[str] = []

    # Celery broker and result backend.
    redis_url: SecretStr = SecretStr("redis://localhost:6379/0")
    # Listen for Postgres notifications and relay them to WebSocket clients.
    realtime_enabled: bool = True

    @property
    def libpq_dsn(self) -> str:
        """The database URL without the SQLAlchemy driver suffix, for plain asyncpg."""
        return self.database_url.get_secret_value().replace("+asyncpg", "", 1)

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION


@lru_cache
def get_settings() -> Settings:
    return Settings()
