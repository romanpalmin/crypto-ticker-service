"""Общие фикстуры тестов: SQLite in-memory вместо PostgreSQL."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import models  # noqa: F401 — регистрирует таблицы в Base.metadata
from app.db.base import Base, build_engine, build_session_factory


@pytest.fixture
def sqlite_engine() -> Iterator[Engine]:
    """In-memory SQLite с созданными таблицами — тесты без внешних сервисов."""
    engine = build_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session_factory(sqlite_engine: Engine) -> sessionmaker[Session]:
    """Фабрика сессий, привязанная к тестовому engine."""
    return build_session_factory(sqlite_engine)
