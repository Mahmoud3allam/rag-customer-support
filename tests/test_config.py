"""Config tests: pure logic, no network, no real .env needed."""

import pytest

from app.core.config import ConfigError, normalize_database_url


@pytest.mark.parametrize("raw", [
    "postgresql://u:p@host:5432/postgres",
    "postgres://u:p@host:5432/postgres",
    "postgresql+psycopg://u:p@host:5432/postgres",
    "  postgresql://u:p@host:5432/postgres\n",
])
def test_normalize_database_url_uses_psycopg3(raw: str) -> None:
    assert normalize_database_url(raw) == "postgresql+psycopg://u:p@host:5432/postgres"


def test_normalize_database_url_rejects_other_schemes() -> None:
    with pytest.raises(ConfigError):
        normalize_database_url("mysql://u:p@host/db")
