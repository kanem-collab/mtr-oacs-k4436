"""Helpers for tests that need a real PostgreSQL database."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from oacs.settings import get_settings

TEST_DATABASE_URL_ENV = "OACS_TEST_DATABASE_URL"
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def migrated_database_url() -> Iterator[str]:
    """Rebuild the test database from the migrations, yield its URL, then tear it down.

    Skips the calling tests when OACS_TEST_DATABASE_URL is not set. The database it names is
    wiped: never point it at one holding data.
    """
    url = os.environ.get(TEST_DATABASE_URL_ENV)
    if not url:
        pytest.skip(f"set {TEST_DATABASE_URL_ENV} to run tests against PostgreSQL")

    previous = os.environ.get("OACS_DATABASE_URL")
    os.environ["OACS_DATABASE_URL"] = url  # alembic/env.py reads it through get_settings()
    get_settings.cache_clear()
    config = Config(str(ALEMBIC_INI))
    try:
        # Downgrade first so a database left over from an earlier run starts clean; this also
        # checks that every migration's downgrade works.
        command.downgrade(config, "base")
        command.upgrade(config, "head")
        yield url
        command.downgrade(config, "base")
    finally:
        if previous is None:
            os.environ.pop("OACS_DATABASE_URL", None)
        else:
            os.environ["OACS_DATABASE_URL"] = previous
        get_settings.cache_clear()
