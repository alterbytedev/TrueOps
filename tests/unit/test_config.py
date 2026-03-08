"""Unit tests for app_db.config.build_database_uri."""

import pytest

from app_db import config


def test_build_database_uri_uses_database_url_when_set(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://custom:5432/mydb")
    monkeypatch.delenv("DB_USER", raising=False)
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.delenv("DB_PORT", raising=False)
    monkeypatch.delenv("DB_NAME", raising=False)

    result = config.build_database_uri()
    assert result == "postgresql://custom:5432/mydb"


def test_build_database_uri_builds_from_db_vars(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_USER", "myuser")
    monkeypatch.setenv("DB_PASSWORD", "mypass")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_NAME", "mydb")

    result = config.build_database_uri()
    assert result == "postgresql+psycopg2://myuser:mypass@localhost:5432/mydb"


def test_build_database_uri_raises_when_missing_vars(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_USER", raising=False)
    monkeypatch.delenv("DB_PASSWORD", raising=False)
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.delenv("DB_PORT", raising=False)
    monkeypatch.delenv("DB_NAME", raising=False)

    with pytest.raises(RuntimeError) as exc_info:
        config.build_database_uri()
    assert "Missing PostgreSQL configuration" in str(exc_info.value)
