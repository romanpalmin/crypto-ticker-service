"""Конфигурация Celery: брокер, backend и расписание периодических задач."""

from celery import Celery

from app.config import Settings

COLLECT_PRICES_TASK = "app.tasks.collect.collect_prices"


def build_celery_app(settings: Settings) -> Celery:
    """Собрать Celery-приложение; расписание берётся из настроек."""
    celery_app = Celery(
        "crypto_ticker",
        broker=settings.redis_url,
        backend=settings.redis_url,
        include=["app.tasks.collect"],
    )
    celery_app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        beat_schedule={
            "collect-prices": {
                "task": COLLECT_PRICES_TASK,
                "schedule": float(settings.collect_interval_seconds),
            },
        },
    )
    return celery_app


# Модульный экземпляр — требование CLI Celery (`-A app.tasks.celery_app:celery_app`).
# Это не изменяемое состояние: настройки читаются один раз при старте процесса,
# а engine и сессии создаются внутри задачи.
celery_app = build_celery_app(Settings())
