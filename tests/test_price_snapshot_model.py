"""Модель PriceSnapshot: точность цены, метка времени, составной индекс."""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import Engine, inspect, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import PriceSnapshot
from app.domain import Ticker

COLLECTED_AT = datetime(2026, 12, 1, 21, 30, tzinfo=UTC)


def test_snapshot_is_stored_with_exact_price(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as session:
        session.add(
            PriceSnapshot(
                ticker=Ticker.BTC_USD.value,
                price=Decimal("60482.12345678"),
                collected_at=COLLECTED_AT,
            )
        )
        session.commit()

    with session_factory() as session:
        stored = session.scalars(select(PriceSnapshot)).one()

    assert stored.ticker == "btc_usd"
    # NUMERIC(20, 8), а не float: значение не теряет знаки после запятой.
    assert stored.price == Decimal("60482.12345678")
    # SQLite не хранит таймзону, PostgreSQL хранит; сравниваем момент времени.
    assert stored.collected_at.replace(tzinfo=UTC) == COLLECTED_AT


def test_composite_index_exists(sqlite_engine: Engine) -> None:
    indexes = inspect(sqlite_engine).get_indexes("price_snapshots")

    assert any(
        index["name"] == "ix_price_snapshots_ticker_collected_at"
        and index["column_names"] == ["ticker", "collected_at"]
        for index in indexes
    )
