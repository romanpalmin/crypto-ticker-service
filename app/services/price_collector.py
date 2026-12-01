"""Сервис сбора index-цен в БД."""

import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from app.db.models import PriceSnapshot
from app.deribit.client import DeribitClient
from app.deribit.errors import DeribitError
from app.domain import Ticker

logger = logging.getLogger(__name__)


class PriceCollector:
    """Опрашивает Deribit по всем тикерам и сохраняет снимки цен.

    Ошибка одного тикера не роняет цикл: запросы изолированы, в БД уходит всё,
    что удалось получить. Если не удалось ничего — сессия не открывается вовсе.
    Фабрика сессий передаётся снаружи: у приложения и у Celery-воркера она своя,
    модульного состояния нет.
    """

    def __init__(
        self,
        client: DeribitClient,
        session_factory: sessionmaker[Session],
        tickers: tuple[Ticker, ...] = tuple(Ticker),
    ) -> None:
        self._client = client
        self._session_factory = session_factory
        self._tickers = tickers

    def collect_once(self) -> list[PriceSnapshot]:
        """Собрать цены и сохранить их одной транзакцией.

        Возвращает сохранённые снимки (пустой список — если не удалось ничего).
        """
        collected_at = int(datetime.now(UTC).timestamp())
        snapshots: list[PriceSnapshot] = []
        for ticker in self._tickers:
            try:
                price = self._client.fetch_index_price(ticker)
            except DeribitError as exc:
                logger.warning("Не удалось получить цену %s: %s", ticker.value, exc)
                continue
            snapshots.append(
                PriceSnapshot(
                    ticker=ticker.value,
                    # str-обёртка сохраняет то число, которое вернул API,
                    # без «хвоста» двоичного представления float.
                    price=Decimal(str(price)),
                    collected_at=collected_at,
                )
            )
        if snapshots:
            with self._session_factory() as session:
                session.add_all(snapshots)
                session.commit()
        return snapshots
