"""Базовый класс моделей и фабрики SQLAlchemy.

Engine и фабрика сессий создаются функциями и передаются владельцу
(приложение FastAPI кладёт их в ``app.state``, воркер Celery — в свой
контекст). Модульных глобальных engine/session нет.
"""

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Базовый класс декларативных моделей."""


def build_engine(database_url: str) -> Engine:
    """Создать engine SQLAlchemy для указанного DSN."""
    return create_engine(database_url, pool_pre_ping=True)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Создать фабрику сессий, привязанную к engine.

    ``autoflush=False`` — осознанно: изменения попадают в БД только явным
    ``flush()``/``commit()``, и запрос в той же сессии не «подхватывает»
    случайные несохранённые объекты. Коллектор коммитит сам, API только читает.
    ``expire_on_commit=False`` — чтобы объект оставался читаемым после коммита
    без дополнительного SELECT.
    """
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
