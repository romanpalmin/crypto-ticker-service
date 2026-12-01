"""Эндпоинты цен: все записи по тикеру, последняя цена, история за период."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Select, select

from app.api.deps import SessionDep, TickerQuery
from app.api.schemas import PriceOut
from app.db.models import PriceSnapshot

router = APIRouter(prefix="/prices", tags=["prices"])

DEFAULT_LIMIT = 500
MAX_LIMIT = 5000

LimitQuery = Annotated[
    int,
    Query(ge=1, le=MAX_LIMIT, description="Сколько последних записей вернуть"),
]


def _newest_first(ticker: str) -> Select[tuple[PriceSnapshot]]:
    """Запрос по тикеру, от свежих записей к старым.

    ``id`` в сортировке — разрешение ничьей: у двух замеров одного тикера
    время может совпасть до секунды (повторный запуск), порядок должен быть
    стабильным.
    """
    return (
        select(PriceSnapshot)
        .where(PriceSnapshot.ticker == ticker)
        .order_by(PriceSnapshot.collected_at.desc(), PriceSnapshot.id.desc())
    )


@router.get("", response_model=list[PriceOut], summary="Все сохранённые цены по тикеру")
def read_prices(
    session: SessionDep,
    ticker: TickerQuery,
    limit: LimitQuery = DEFAULT_LIMIT,
) -> list[PriceOut]:
    """Вернуть сохранённые замеры по указанной валюте, от новых к старым."""
    statement = _newest_first(ticker.value).limit(limit)
    return [PriceOut.from_snapshot(row) for row in session.scalars(statement)]


@router.get(
    "/latest",
    response_model=PriceOut,
    summary="Последняя сохранённая цена валюты",
    responses={404: {"description": "Для тикера ещё нет сохранённых цен"}},
)
def read_latest_price(session: SessionDep, ticker: TickerQuery) -> PriceOut:
    """Вернуть самый свежий замер по указанной валюте."""
    statement = _newest_first(ticker.value).limit(1)
    snapshot = session.scalars(statement).first()
    if snapshot is None:
        raise HTTPException(
            status_code=404,
            detail=f"Для тикера {ticker.value} ещё нет сохранённых цен",
        )
    return PriceOut.from_snapshot(snapshot)


@router.get(
    "/history",
    response_model=list[PriceOut],
    summary="Цены валюты за период",
    responses={422: {"description": "from больше to"}},
)
def read_price_history(
    session: SessionDep,
    ticker: TickerQuery,
    from_ts: Annotated[
        int,
        Query(alias="from", ge=0, description="Начало периода, UNIX timestamp (включительно)"),
    ],
    to_ts: Annotated[
        int,
        Query(alias="to", ge=0, description="Конец периода, UNIX timestamp (включительно)"),
    ],
    limit: LimitQuery = DEFAULT_LIMIT,
) -> list[PriceOut]:
    """Вернуть замеры валюты, попавшие в отрезок ``from``–``to`` (границы включительно)."""
    if from_ts > to_ts:
        raise HTTPException(status_code=422, detail="Параметр from не может быть больше to")
    statement = (
        _newest_first(ticker.value)
        .where(PriceSnapshot.collected_at >= from_ts, PriceSnapshot.collected_at <= to_ts)
        .limit(limit)
    )
    return [PriceOut.from_snapshot(row) for row in session.scalars(statement)]
