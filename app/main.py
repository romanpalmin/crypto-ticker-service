"""Точка входа FastAPI-приложения.

Запуск: ``uvicorn app.main:create_app --factory`` — фабрика создаёт экземпляр
приложения без модульных глобальных объектов.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api import pages, prices
from app.config import Settings
from app.db.base import build_engine, build_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    """Собрать приложение с настройками и ресурсами времени жизни."""
    app_settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(app_settings.database_url)
        application.state.settings = app_settings
        application.state.engine = engine
        application.state.session_factory = build_session_factory(engine)
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title="Crypto Ticker Service",
        version=__version__,
        lifespan=lifespan,
    )

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Liveness-проверка: процесс жив и отвечает."""
        return {"status": "ok"}

    application.include_router(pages.router)
    application.include_router(prices.router)

    return application
