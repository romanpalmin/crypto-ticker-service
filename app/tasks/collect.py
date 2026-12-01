"""Celery-задача сбора цен."""

import logging

from app.config import Settings
from app.db.base import build_engine, build_session_factory
from app.deribit.client import DeribitClient
from app.services.price_collector import PriceCollector
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def run_collection(settings: Settings) -> int:
    """Один цикл сбора: Deribit → коллектор → PostgreSQL.

    Возвращает число сохранённых снимков. Engine создаётся на цикл и
    закрывается в ``finally``: при интервале в минуту цена пула соединений
    пренебрежима, зато воркер не держит ресурсы между задачами и не заводит
    модульного состояния.
    """
    engine = build_engine(settings.database_url)
    try:
        session_factory = build_session_factory(engine)
        with DeribitClient.from_settings(settings) as client:
            collector = PriceCollector(client, session_factory)
            return len(collector.collect_once())
    finally:
        engine.dispose()


@celery_app.task(name="app.tasks.collect.collect_prices")
def collect_prices() -> int:
    """Периодическая задача beat: собрать и сохранить текущие index-цены."""
    saved = run_collection(Settings())
    logger.info("Сохранено снимков: %s", saved)
    return saved
