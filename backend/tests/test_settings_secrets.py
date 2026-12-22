"""Where secrets come from, and the ones refused outside development."""

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from oacs.settings import Settings

STRONG = "a-long-generated-value"


def make(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_password_from_a_secrets_file(tmp_path: Path) -> None:
    (tmp_path / "oacs_database_password").write_text("p@ss/word:1\n")
    settings = make(_secrets_dir=tmp_path, database_url="postgresql+asyncpg://oacs@db:5432/oacs")
    # Escaped, so characters with a meaning in URLs are safe in a password.
    assert settings.database_url.get_secret_value() == (
        "postgresql+asyncpg://oacs:p%40ss%2Fword%3A1@db:5432/oacs"
    )
    assert settings.libpq_dsn == "postgresql://oacs:p%40ss%2Fword%3A1@db:5432/oacs"


@pytest.mark.parametrize("environment", ["staging", "production"])
@pytest.mark.parametrize("password", ["", ":oacs", ":change-me"])
def test_development_password_is_refused(environment: str, password: str) -> None:
    url = f"postgresql+asyncpg://oacs{password}@db/oacs"
    with pytest.raises(ValidationError, match="OACS_DATABASE_PASSWORD") as exc:
        make(environment=environment, database_url=url)
    # The message ends up in logs.
    assert url not in str(exc.value)
    make(environment="local", database_url=url)


def test_a_real_password_is_accepted() -> None:
    settings = make(
        environment="production",
        database_url="postgresql+asyncpg://oacs@db/oacs",
        database_password=STRONG,
        media_signing_key=STRONG * 2,
    )
    assert STRONG not in repr(settings)


def test_signing_key_is_required_and_long() -> None:
    with pytest.raises(ValidationError, match="OACS_MEDIA_SIGNING_KEY"):
        make(environment="production", database_password=STRONG)
    with pytest.raises(ValidationError, match="OACS_MEDIA_SIGNING_KEY"):
        make(media_signing_key="short")


def test_plain_http_to_opms_must_be_accepted() -> None:
    def deployed(**opms: object) -> Settings:
        return Settings(
            environment="production",
            database_url="postgresql+asyncpg://oacs:long-and-random@db/oacs",
            media_signing_key="k" * 32,
            _env_file=None,
            **opms,
        )

    deployed()  # OPMS is not used
    with pytest.raises(ValidationError, match="OACS_OPMS_ALLOW_HTTP"):
        deployed(opms_username="oacs", opms_base_url="http://opms.example/open/api")
    deployed(
        opms_username="oacs", opms_base_url="http://opms.example/open/api", opms_allow_http=True
    )
    deployed(opms_username="oacs", opms_base_url="https://opms.example/open/api")
