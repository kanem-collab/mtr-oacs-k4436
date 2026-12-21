"""Application settings, read from environment variables prefixed with ``OACS_``."""

from datetime import timedelta
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from pydantic import Field, PostgresDsn, SecretStr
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

    # Sessions [PS §5.2.1, §5.3.4]. The PS examples are 30 and 60 minutes; the Engineer
    # approves the final values.
    session_idle_timeout_minutes: int = Field(default=30, ge=1)
    session_max_age_minutes: int = Field(default=60, ge=1)
    # last_seen_at is written at most this often, so each request does not write a row.
    session_touch_interval_seconds: int = Field(default=60, ge=0)
    session_cookie_name: str = "oacs_session"
    # None means: Secure everywhere except local and test, which run over plain HTTP.
    session_cookie_secure: bool | None = None

    # Lockout after repeated failed sign-ins [architecture §4.2].
    login_max_failed_attempts: int = Field(default=5, ge=1)
    login_lockout_minutes: int = Field(default=15, ge=1)

    # Video and images. Keys in media_files are paths relative to this folder. Relative to the
    # working directory: the default suits running from backend/ with the repo's data/ folder.
    media_root: Path = Path("../data")

    # The demo routes (moved from the Node demo server) read and write the JSONL files under
    # <demo_repo_root>/data/curated, and serve media under data/ and ai/models/demos. The default
    # suits running from backend/: the repository root.
    demo_repo_root: Path = Path("..")
    # Label Studio, which reviewers correct detections in. Its tasks are imported, and its
    # local database read, with this Python (default: <repo>/.venv-labelstudio/bin/python).
    label_studio_url: str = "http://127.0.0.1:8081"
    label_studio_python: Path | None = None
    label_studio_default_project_title: str = "MTR_demo"
    # Legacy fallback project when the default title is not in Label Studio.
    label_studio_project_id: str = ""
    # Only for clips outside data/: Label Studio then fetches them from
    # <label_studio_media_base>/api/v1/media?path=...&token=<media_token>, which accepts the
    # token instead of a session. Empty: GET /api/v1/media needs a session.
    label_studio_media_base: str = ""
    media_token: SecretStr = SecretStr("")
    # The AI workers the demo routes run (defaults: the venvs and weights under the repo root,
    # as the Node demo server used). The spark detector shares the OHL detector's Python unless
    # set.
    arc_vlm_python: Path | None = None  # <repo>/.venv-arc-vlm/bin/python
    ohl_detect_python: Path | None = None  # <repo>/.venv-yolo/bin/python
    spark_detect_python: Path | None = None
    ohl_section_insulator_weights: Path | None = (
        None  # <repo>/models/yolo-section-insulator/best.pt
    )
    ohl_neutral_section_weights: Path | None = (
        None  # <repo>/models/yolo-neutral-section-crop/best.pt
    )
    spark_dualhead_weights: Path | None = (
        None  # <repo>/ai/models/spark-dualhead-yolo/v2.1/dualhead.pt
    )
    # Check the retrain schedule at startup and hourly. None: on, except in the test environment.
    demo_retrain_scheduler: bool | None = None

    # Housekeeping: ended sessions are deleted after this many days. The sign-in log
    # (auth_events) is kept for 180 days [PS §5.3.3], fixed in the database.
    session_retention_days: int = Field(default=30, ge=1)

    @property
    def libpq_dsn(self) -> str:
        """The database URL without the SQLAlchemy driver suffix, for plain asyncpg."""
        return self.database_url.get_secret_value().replace("+asyncpg", "", 1)

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @property
    def session_idle_timeout(self) -> timedelta:
        return timedelta(minutes=self.session_idle_timeout_minutes)

    @property
    def session_max_age(self) -> timedelta:
        return timedelta(minutes=self.session_max_age_minutes)

    @property
    def session_touch_interval(self) -> timedelta:
        return timedelta(seconds=self.session_touch_interval_seconds)

    @property
    def login_lockout(self) -> timedelta:
        return timedelta(minutes=self.login_lockout_minutes)

    @property
    def retrain_scheduler_enabled(self) -> bool:
        if self.demo_retrain_scheduler is not None:
            return self.demo_retrain_scheduler
        return self.environment is not Environment.TEST

    @property
    def cookie_secure(self) -> bool:
        if self.session_cookie_secure is not None:
            return self.session_cookie_secure
        return self.environment not in (Environment.LOCAL, Environment.TEST)


@lru_cache
def get_settings() -> Settings:
    return Settings()
