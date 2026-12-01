"""API цен: все записи, последняя цена, история за период."""

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db.base import Base, build_engine, build_session_factory
from app.db.models import PriceSnapshot
from app.domain import Ticker
from app.main import create_app

BTC = Ticker.BTC_USD.value
ETH = Ticker.ETH_USD.value
BASE_TS = 1_800_000_000


@pytest.fixture
def api_settings(tmp_path: Path) -> Settings:
    """Настройки с отдельным файлом SQLite на каждый тест."""
    return Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path / 'api.db'}",
        redis_url="redis://localhost:6379/15",
    )


@pytest.fixture
def session_factory(api_settings: Settings) -> Iterator[sessionmaker[Session]]:
    """Фабрика сессий к той же базе, что видит приложение."""
    engine = build_engine(api_settings.database_url)
    Base.metadata.create_all(engine)
    try:
        yield build_session_factory(engine)
    finally:
        engine.dispose()


@pytest.fixture
def client(
    api_settings: Settings,
    session_factory: sessionmaker[Session],  # noqa: ARG001 — создаёт таблицы до запросов
) -> Iterator[TestClient]:
    """HTTP-клиент с поднятым приложением (lifespan создаёт engine)."""
    with TestClient(create_app(api_settings)) as test_client:
        yield test_client


def add_snapshot(
    session_factory: sessionmaker[Session],
    ticker: str,
    price: str,
    timestamp: int,
) -> None:
    with session_factory() as session:
        session.add(PriceSnapshot(ticker=ticker, price=Decimal(price), collected_at=timestamp))
        session.commit()


def test_returns_only_requested_ticker_newest_first(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)
    add_snapshot(session_factory, ETH, "1600.00", BASE_TS + 60)
    add_snapshot(session_factory, BTC, "60100.00", BASE_TS + 60)
    add_snapshot(session_factory, BTC, "60200.00", BASE_TS + 120)

    response = client.get("/prices", params={"ticker": BTC})

    assert response.status_code == 200
    payload = response.json()
    assert [row["timestamp"] for row in payload] == [BASE_TS + 120, BASE_TS + 60, BASE_TS]
    assert {row["ticker"] for row in payload} == {BTC}


def test_response_fields_have_expected_types(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60601.82", BASE_TS)

    row = client.get("/prices", params={"ticker": BTC}).json()[0]

    assert row == {"ticker": BTC, "price": 60601.82, "timestamp": BASE_TS}
    assert isinstance(row["price"], float)
    assert isinstance(row["timestamp"], int)


def test_limit_returns_the_newest_rows(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    for offset in (0, 60, 120):
        add_snapshot(session_factory, BTC, "60000.00", BASE_TS + offset)

    payload = client.get("/prices", params={"ticker": BTC, "limit": 2}).json()

    assert [row["timestamp"] for row in payload] == [BASE_TS + 120, BASE_TS + 60]


@pytest.mark.parametrize("limit", [0, -1, 5001])
def test_limit_out_of_range_is_rejected(client: TestClient, limit: int) -> None:
    response = client.get("/prices", params={"ticker": BTC, "limit": limit})

    assert response.status_code == 422


def test_ticker_is_required(client: TestClient) -> None:
    assert client.get("/prices").status_code == 422


def test_empty_ticker_collection_is_200_and_empty(client: TestClient) -> None:
    response = client.get("/prices", params={"ticker": BTC})

    assert response.status_code == 200
    assert response.json() == []


def test_unknown_ticker_is_rejected(client: TestClient) -> None:
    assert client.get("/prices", params={"ticker": "doge_usd"}).status_code == 422


def test_latest_returns_the_newest_snapshot(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)
    add_snapshot(session_factory, BTC, "60200.00", BASE_TS + 60)

    response = client.get("/prices/latest", params={"ticker": BTC})

    assert response.status_code == 200
    assert response.json() == {"ticker": BTC, "price": 60200.0, "timestamp": BASE_TS + 60}


def test_latest_is_404_when_ticker_has_no_data(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)

    response = client.get("/prices/latest", params={"ticker": ETH})

    assert response.status_code == 404
    assert ETH in response.json()["detail"]


def test_history_filters_by_period_inclusively(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    for offset in (0, 60, 120, 180):
        add_snapshot(session_factory, BTC, "60000.00", BASE_TS + offset)

    response = client.get(
        "/prices/history",
        params={"ticker": BTC, "from": BASE_TS + 60, "to": BASE_TS + 120},
    )

    assert response.status_code == 200
    assert [row["timestamp"] for row in response.json()] == [BASE_TS + 120, BASE_TS + 60]


def test_history_respects_ticker(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)
    add_snapshot(session_factory, ETH, "1600.00", BASE_TS)

    payload = client.get(
        "/prices/history",
        params={"ticker": ETH, "from": BASE_TS, "to": BASE_TS + 60},
    ).json()

    assert [row["ticker"] for row in payload] == [ETH]


def test_history_rejects_reversed_period(client: TestClient) -> None:
    response = client.get(
        "/prices/history",
        params={"ticker": BTC, "from": BASE_TS + 120, "to": BASE_TS},
    )

    assert response.status_code == 422
    assert "from" in response.json()["detail"]


@pytest.mark.parametrize("missing", ["from", "to"])
def test_history_requires_both_period_bounds(client: TestClient, missing: str) -> None:
    params = {"ticker": BTC, "from": BASE_TS, "to": BASE_TS + 60}
    del params[missing]

    assert client.get("/prices/history", params=params).status_code == 422


def test_health_still_works(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
