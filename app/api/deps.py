"""Зависимости FastAPI: сессия БД и общие query-параметры."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from app.domain import Ticker


def get_session(request: Request) -> Iterator[Session]:
    """Сессия из фабрики, созданной в lifespan приложения.

    Фабрика лежит в ``app.state`` — модульного engine/session нет, тесты
    подставляют своё приложение со своей базой.
    """
    session_factory = request.app.state.session_factory
    with session_factory() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
TickerQuery = Annotated[
    Ticker,
    Query(description="Тикер инструмента: btc_usd или eth_usd"),
]
