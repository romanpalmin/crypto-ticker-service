"""Конфигурация Celery: брокер, регистрация задачи, beat-расписание."""

from app.config import Settings
from app.tasks.celery_app import COLLECT_PRICES_TASK, build_celery_app


def build_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"redis_url": "redis://example.test:6379/3"}
    values.update(overrides)
    return Settings(**values)


def test_broker_and_backend_come_from_settings() -> None:
    settings = build_settings()

    celery_app = build_celery_app(settings)

    assert celery_app.conf.broker_url == settings.redis_url
    assert celery_app.conf.result_backend == settings.redis_url


def test_beat_schedule_uses_collect_interval_from_settings() -> None:
    celery_app = build_celery_app(build_settings(collect_interval_seconds=15))

    entry = celery_app.conf.beat_schedule["collect-prices"]

    assert entry["task"] == COLLECT_PRICES_TASK
    assert entry["schedule"] == 15


def test_task_module_is_registered_for_worker() -> None:
    celery_app = build_celery_app(build_settings())

    assert "app.tasks.collect" in celery_app.conf.include
