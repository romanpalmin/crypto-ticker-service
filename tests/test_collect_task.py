"""Задача сбора: связка настроек, клиента, коллектора и БД."""

from pathlib import Path

import pytest
from sqlalchemy import select

from app.config import Settings
from app.db.base import Base, build_engine, build_session_factory
from app.db.models import PriceSnapshot
from app.domain import Ticker
from app.tasks import collect as collect_module


class StubClient:
    """Клиент Deribit, который не ходит в сеть."""

    def __init__(self, prices: dict[Ticker, float]) -> None:
        self._prices = prices
        self.closed = False

    def __enter__(self) -> "StubClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.closed = True

    def fetch_index_price(self, ticker: Ticker) -> float:
        return self._prices[ticker]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite+pysqlite:///{tmp_path / 'collect.db'}",
        redis_url="redis://localhost:6379/15",
    )


@pytest.fixture
def stub_client(monkeypatch: pytest.MonkeyPatch) -> StubClient:
    client = StubClient({Ticker.BTC_USD: 60482.01, Ticker.ETH_USD: 1688.35})
    monkeypatch.setattr(
        collect_module.DeribitClient,
        "from_settings",
        classmethod(lambda cls, settings, **kwargs: client),
    )
    return client


def test_run_collection_writes_snapshots_to_database(
    settings: Settings, stub_client: StubClient
) -> None:
    setup_engine = build_engine(settings.database_url)
    Base.metadata.create_all(setup_engine)
    setup_engine.dispose()

    saved = collect_module.run_collection(settings)

    assert saved == 2
    assert stub_client.closed is True
    verify_engine = build_engine(settings.database_url)
    try:
        with build_session_factory(verify_engine)() as session:
            rows = list(session.scalars(select(PriceSnapshot).order_by(PriceSnapshot.ticker)))
    finally:
        verify_engine.dispose()
    assert [(row.ticker, str(row.price)) for row in rows] == [
        ("btc_usd", "60482.01000000"),
        ("eth_usd", "1688.35000000"),
    ]


def test_run_collection_disposes_engine_even_when_client_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class StubEngine:
        disposed = False

        def dispose(self) -> None:
            self.disposed = True

    engine = StubEngine()

    def failing_client(*args: object, **kwargs: object) -> None:
        raise RuntimeError("Deribit недоступен")

    monkeypatch.setattr(collect_module, "build_engine", lambda _url: engine)
    monkeypatch.setattr(collect_module, "build_session_factory", lambda _engine: object())
    monkeypatch.setattr(
        collect_module.DeribitClient, "from_settings", classmethod(failing_client)
    )

    with pytest.raises(RuntimeError):
        collect_module.run_collection(Settings(database_url="sqlite+pysqlite:///:memory:"))

    assert engine.disposed is True


def test_collect_prices_task_builds_settings_and_returns_count(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created: list[Settings] = []
    stub_settings = Settings(database_url="sqlite+pysqlite:///:memory:")

    def fake_settings() -> Settings:
        return stub_settings

    def fake_run_collection(settings: Settings) -> int:
        created.append(settings)
        return 2

    monkeypatch.setattr(collect_module, "Settings", fake_settings)
    monkeypatch.setattr(collect_module, "run_collection", fake_run_collection)

    assert collect_module.collect_prices() == 2
    assert created == [stub_settings]
