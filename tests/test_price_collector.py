"""Коллектор цен: сохранение снимков и изоляция ошибок по тикерам."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import PriceSnapshot
from app.deribit.errors import DeribitNetworkError, DeribitResponseError
from app.domain import Ticker
from app.services.price_collector import PriceCollector


class FakeDeribitClient:
    """Клиент-заглушка: отдаёт заданную цену или бросает заданную ошибку."""

    def __init__(self, responses: dict[Ticker, float | Exception]) -> None:
        self._responses = responses
        self.requested: list[Ticker] = []

    def fetch_index_price(self, ticker: Ticker) -> float:
        self.requested.append(ticker)
        response = self._responses[ticker]
        if isinstance(response, Exception):
            raise response
        return response


def stored_snapshots(session_factory: sessionmaker[Session]) -> list[PriceSnapshot]:
    with session_factory() as session:
        return list(session.scalars(select(PriceSnapshot).order_by(PriceSnapshot.ticker)))


def test_collects_every_ticker(session_factory: sessionmaker[Session]) -> None:
    client = FakeDeribitClient({Ticker.BTC_USD: 60482.01, Ticker.ETH_USD: 1688.35})

    saved = PriceCollector(client, session_factory).collect_once()

    assert len(saved) == 2
    assert client.requested == [Ticker.BTC_USD, Ticker.ETH_USD]
    assert [(row.ticker, row.price) for row in stored_snapshots(session_factory)] == [
        ("btc_usd", Decimal("60482.01")),
        ("eth_usd", Decimal("1688.35")),
    ]


def test_snapshots_of_one_cycle_share_timestamp(session_factory: sessionmaker[Session]) -> None:
    client = FakeDeribitClient({Ticker.BTC_USD: 1.0, Ticker.ETH_USD: 2.0})
    before = int(datetime.now(UTC).timestamp())

    PriceCollector(client, session_factory).collect_once()

    after = int(datetime.now(UTC).timestamp())
    stamps = {row.collected_at for row in stored_snapshots(session_factory)}
    assert len(stamps) == 1
    stamp = stamps.pop()
    assert before <= stamp <= after
    assert isinstance(stamp, int)


def test_failure_of_one_ticker_does_not_break_another(
    session_factory: sessionmaker[Session],
) -> None:
    client = FakeDeribitClient(
        {Ticker.BTC_USD: DeribitNetworkError("нет сети"), Ticker.ETH_USD: 1688.35}
    )

    saved = PriceCollector(client, session_factory).collect_once()

    assert [snapshot.ticker for snapshot in saved] == ["eth_usd"]
    assert [row.ticker for row in stored_snapshots(session_factory)] == ["eth_usd"]


def test_nothing_collected_means_no_session_and_no_rows() -> None:
    client = FakeDeribitClient(
        {
            Ticker.BTC_USD: DeribitResponseError("битый ответ"),
            Ticker.ETH_USD: DeribitNetworkError("нет сети"),
        }
    )

    def fail_session_factory() -> None:
        pytest.fail("сессия не должна открываться, если сохранять нечего")

    saved = PriceCollector(client, fail_session_factory).collect_once()  # type: ignore[arg-type]

    assert saved == []


def test_ticker_subset_is_respected(session_factory: sessionmaker[Session]) -> None:
    client = FakeDeribitClient({Ticker.BTC_USD: 60482.01, Ticker.ETH_USD: 1688.35})

    saved = PriceCollector(client, session_factory, tickers=(Ticker.ETH_USD,)).collect_once()

    assert [snapshot.ticker for snapshot in saved] == ["eth_usd"]
    assert client.requested == [Ticker.ETH_USD]
