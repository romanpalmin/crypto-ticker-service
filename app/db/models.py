"""ORM-модели приложения."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PriceSnapshot(Base):
    """Снимок index-цены инструмента, полученный в момент сбора.

    ``ticker`` — строка, а не Enum: набор инструментов задаётся перечислением
    ``Ticker`` на границе записи (коллектор и API), поэтому добавление нового
    тикера не требует миграции. ``price`` — NUMERIC(20, 8), а не float:
    цена хранится точно, без двоичной погрешности (8 знаков — как у сатоши).
    ``collected_at`` — timestamptz; время ставит коллектор, а не БД, чтобы все
    снимки одного цикла имели одинаковую метку, а тесты — детерминизм.
    """

    __tablename__ = "price_snapshots"
    __table_args__ = (
        # Основной запрос API — «последние цены по тикеру за период».
        Index("ix_price_snapshots_ticker_collected_at", "ticker", "collected_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(16))
    price: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
