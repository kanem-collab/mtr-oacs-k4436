"""Application settings, read from environment variables prefixed with ``OACS_``.

Any setting can also be a file in /run/secrets named after its variable in lower case
(``oacs_database_password``), where Docker and Kubernetes mount secrets. Keep passwords and keys
there on servers: other tools can read a process's environment. A variable wins over a file.
"""

from datetime import timedelta
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

SECRETS_DIR = Path("/run/secrets")

# In the examples and older setups, so not secret.
KNOWN_PASSWORDS = frozenset({"oacs", "change-me", "postgres", "password"})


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
        secrets_dir=SECRETS_DIR if SECRETS_DIR.is_dir() else None,
        # Errors are logged: leave out the values, which may be secrets.
        hide_input_in_errors=True,
    )

    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    log_json: bool = True

    database_url: SecretStr = SecretStr(
        str(PostgresDsn("postgresql+asyncpg://oacs:oacs@localhost:5432/oacs"))
    )
    # Put into database_url, so that the password can be a secret on its own.
    database_password: SecretStr | None = None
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

    # Single sign-on with an OpenID Connect provider [architecture, Appendix D item 8]. Off
    # unless sso_issuer is set. The provider must allow sso_redirect_url, which is this
    # backend's /api/v1/auth/sso/callback as the browser sees it.
    sso_issuer: str = ""
    sso_client_id: str = ""
    sso_client_secret: SecretStr | None = None
    sso_redirect_url: str = ""
    # The web client, where the browser ends up. In development: http://localhost:5173/
    sso_return_url: str = "/"
    sso_name: str = "MTR single sign-on"
    sso_scopes: str = "openid profile email"
    # Which claim finds the account: "email" matches its email, the other its username.
    sso_user_claim: Literal["email", "preferred_username"] = "email"

    # Video and images. Keys in media_files are paths relative to this folder. Relative to the
    # working directory: the default suits running from backend/ with the repo's data/ folder.
    media_root: Path = Path("../data")

    # OPMS, through NANNAR's openAPI. Its URLs hold the password, so they are never logged.
    # No default: this repository is public, so the address is only ever set in the environment.
    opms_base_url: str = ""
    # NANNAR offers only plain HTTP so far, which shows the password and the data to anyone on
    # the way [PS §5.6.2; architecture, risk R1]. Staging and production refuse it unless this
    # says the risk is accepted, for a connector on an isolated host.
    opms_allow_http: bool = False
    opms_username: str = ""
    opms_password: SecretStr | None = None
    # Lines the scheduled jobs collect every day, for example ["tml"]. None by default.
    opms_collect_lines: list[str] = []
    # Clips to collect per day at least [PS §4.5.9.1]. Fewer is reported, not an error.
    opms_daily_clip_minimum: int = Field(default=800, ge=0)
    # Downloading files stops while the media disk has less than this free (2 GB by default).
    opms_min_free_bytes: int = Field(default=2_000_000_000, ge=0)
    # Alarms whose files are downloaded at the same time. OPMS sends about 50 KB/s per connection,
    # and 8 at once each got that. More has not been tried: ask NANNAR first.
    opms_download_workers: int = Field(default=8, ge=1, le=32)

    # Signs the links to media files, which open one file without a session. At least 32
    # characters, and the same on every copy of the API. Empty in development: a random key,
    # so links stop working at a restart.
    media_signing_key: SecretStr = SecretStr("")
    # A link works for one to two times this long.
    media_link_minutes: int = Field(default=5, ge=1, le=60)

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
    # <label_studio_media_base>/api/v1/media by a signed link, which needs no session. The link
    # is stored in the labelling task, so it has to last until the task is done.
    label_studio_media_base: str = ""
    label_studio_link_days: int = Field(default=7, ge=1, le=30)
    # The Training data page sends clips through Label Studio's API: this user's legacy API token,
    # and the project OACS creates and keeps in step with the class list.
    label_studio_api_token: SecretStr = SecretStr("")
    label_studio_training_project: str = "OACS training"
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

    @model_validator(mode="after")
    def _database_secret(self) -> Self:
        url = make_url(self.database_url.get_secret_value())
        if self.database_password is not None:
            url = url.set(password=self.database_password.get_secret_value().strip())
            self.database_url = SecretStr(url.render_as_string(hide_password=False))
        if self.is_deployed and (not url.password or url.password in KNOWN_PASSWORDS):
            raise ValueError(
                f"{self.environment} needs its own database password: "
                "set OACS_DATABASE_PASSWORD or /run/secrets/oacs_database_password"
            )
        return self

    @model_validator(mode="after")
    def _sso_complete(self) -> Self:
        if self.sso_issuer:
            if not self.sso_client_id or not self.sso_redirect_url:
                raise ValueError(
                    "Single sign-on also needs OACS_SSO_CLIENT_ID and OACS_SSO_REDIRECT_URL"
                )
            urls = (self.sso_issuer, self.sso_redirect_url)
            if self.is_deployed and not all(u.startswith("https://") for u in urls):
                raise ValueError("Single sign-on addresses must use HTTPS")
        return self

    @model_validator(mode="after")
    def _signing_key_strong(self) -> Self:
        length = len(self.media_signing_key.get_secret_value())
        if (length or self.is_deployed) and length < 32:
            raise ValueError("OACS_MEDIA_SIGNING_KEY needs at least 32 characters")
        return self

    @model_validator(mode="after")
    def _opms_encrypted(self) -> Self:
        plain = self.opms_base_url.lower().startswith("http://")
        if self.is_deployed and self.opms_username and plain and not self.opms_allow_http:
            raise ValueError(
                "OPMS would be called over plain HTTP. Set an https:// OACS_OPMS_BASE_URL, or "
                "OACS_OPMS_ALLOW_HTTP=true to accept the risk"
            )
        return self

    @property
    def is_deployed(self) -> bool:
        """Staging or production: development defaults are refused."""
        return self.environment in (Environment.STAGING, Environment.PRODUCTION)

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
    def media_link_lifetime(self) -> timedelta:
        return timedelta(minutes=self.media_link_minutes)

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
        return self.is_deployed


@lru_cache
def get_settings() -> Settings:
    return Settings()
