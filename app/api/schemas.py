"""Pydantic-схемы ответов API."""

from pydantic import BaseModel, Field

from app.db.models import PriceSnapshot
from app.domain import Ticker


class PriceOut(BaseModel):
    """Один замер цены в формате API."""

    ticker: Ticker = Field(description="Тикер инструмента")
    price: float = Field(description="Index-цена на момент замера")
    timestamp: int = Field(description="Время замера, UNIX timestamp (UTC)")

    @classmethod
    def from_snapshot(cls, snapshot: PriceSnapshot) -> "PriceOut":
        """Собрать ответ из ORM-объекта.

        В БД цена лежит точным NUMERIC, наружу отдаём числом JSON: для цен
        двойная точность (15–17 значащих цифр) с запасом покрывает формат
        «до 8 знаков после запятой».
        """
        return cls(
            ticker=Ticker(snapshot.ticker),
            price=float(snapshot.price),
            timestamp=snapshot.collected_at,
        )
