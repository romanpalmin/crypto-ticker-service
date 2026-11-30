"""Конфигурация приложения: значения читаются из переменных окружения или .env."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки сервиса.

    Экземпляр создаётся явно (в фабрике приложения или в воркере Celery) и
    передаётся по зависимостям — модульных глобальных объектов нет.
    """

    # extra="forbid" — лишний ключ в .env (опечатка вроде DATABSE_URL) валит
    # старт с ValidationError, а не тихо подменяется дефолтом. Посторонние
    # переменные окружения (шелл, CI, docker env) не мешают: из env берутся
    # только имена, совпадающие с полями настроек.
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    database_url: str = Field(
        default="postgresql+psycopg://crypto:crypto@localhost:5432/crypto_ticker",
        description="DSN PostgreSQL (SQLAlchemy).",
    )
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        description="DSN Redis — брокер и backend Celery.",
    )
    deribit_base_url: str = Field(
        default="https://www.deribit.com/api/v2",
        description="Базовый URL публичного API Deribit.",
    )
    deribit_timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        description="Таймаут одного HTTP-запроса к Deribit.",
    )
    collect_interval_seconds: int = Field(
        default=60,
        gt=0,
        description="Интервал сбора цен, секунды (период Celery beat).",
    )
