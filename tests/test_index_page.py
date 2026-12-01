"""Страница на корне: HTML-витрина поверх тех же данных, что отдаёт API."""

import re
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
    return Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path / 'page.db'}",
        redis_url="redis://localhost:6379/15",
    )


@pytest.fixture
def session_factory(api_settings: Settings) -> Iterator[sessionmaker[Session]]:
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


def test_root_returns_html(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_empty_database_explains_first_measurement(client: TestClient) -> None:
    page = client.get("/").text

    assert page.count("данных пока нет") == 2  # по карточке на каждый тикер
    assert page.count("график появится после двух замеров") == 2
    assert "Первый замер появится в течение минуты" in page


def test_page_auto_refreshes(client: TestClient) -> None:
    page = client.get("/").text

    assert 'http-equiv="refresh" content="30"' in page


def test_shows_latest_price_per_ticker(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)
    add_snapshot(session_factory, BTC, "60601.82", BASE_TS + 60)
    add_snapshot(session_factory, ETH, "1688.13", BASE_TS + 60)

    page = client.get("/").text

    assert "60 601.82" in page  # карточка — последняя цена, а не первая
    assert "60 000.00" in page  # в таблице остаются все замеры
    assert "1 688.13" in page
    assert "данных пока нет" not in page


def test_time_rendered_as_utc(session_factory: sessionmaker[Session], client: TestClient) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)

    page = client.get("/").text

    assert "15.01.2027 08:00:00" in page


def test_chart_placeholder_until_two_measurements(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)

    page = client.get("/").text

    assert "график появится после двух замеров" in page
    assert "<polyline" not in page


def test_chart_points_map_time_to_x_and_price_to_y(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "100.00", BASE_TS)
    add_snapshot(session_factory, BTC, "200.00", BASE_TS + 60)

    page = client.get("/").text

    points = re.search(r'points="([^"]+)"', page)
    assert points is not None
    coords = [tuple(float(n) for n in pair.split(",")) for pair in points.group(1).split()]
    assert coords[0][0] < coords[-1][0]  # время растёт слева направо
    assert coords[0][1] > coords[-1][1]  # цена выросла — вторая точка выше


def test_flat_chart_is_centered(session_factory: sessionmaker[Session], client: TestClient) -> None:
    add_snapshot(session_factory, BTC, "100.00", BASE_TS)
    add_snapshot(session_factory, BTC, "100.00", BASE_TS + 60)

    page = client.get("/").text

    points = re.search(r'points="([^"]+)"', page)
    assert points is not None
    ys = [float(pair.split(",")[1]) for pair in points.group(1).split()]
    assert ys == [70.0, 70.0]  # середина области графика, а не нижняя граница


def test_card_keeps_ticker_outside_recent_table_window(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    # Эфир «отстал»: его единственный замер вытеснен из окна последних 12 строк
    # более свежими биткоинами, но карточка обязана показать цену.
    add_snapshot(session_factory, ETH, "1650.00", BASE_TS)
    for index in range(14):
        add_snapshot(session_factory, BTC, "60000.00", BASE_TS + 60 * (index + 1))

    page = client.get("/").text

    # Ассерт строго по карточке: иначе цена eth попадает в подпись графика
    # («последние 15 замеров: 1 650.00 – 60 000.00») и сломанная карточка
    # проходит проверку.
    card = re.search(r'<div class="name">ETH / USD</div><div class="value">([^<]+)</div>', page)
    assert card is not None, "карточки ETH нет на странице"
    assert card.group(1) == "1 650.00"
    assert page.count("данных пока нет") == 0


def test_links_to_docs_and_endpoints(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60000.00", BASE_TS)

    page = client.get("/").text

    assert 'href="/docs"' in page
    assert "/prices/latest?ticker=btc_usd" in page


def test_root_is_hidden_from_openapi(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    assert "/" not in paths
    assert {"/prices", "/prices/latest", "/prices/history"} <= set(paths)


def test_api_contract_unchanged_by_page(
    session_factory: sessionmaker[Session], client: TestClient
) -> None:
    add_snapshot(session_factory, BTC, "60601.82", BASE_TS)

    response = client.get("/prices/latest", params={"ticker": BTC})

    assert response.status_code == 200
    assert response.json() == {"ticker": BTC, "price": 60601.82, "timestamp": BASE_TS}
