"""HTTP-клиент публичного API Deribit."""

import time
from collections.abc import Callable
from typing import Any

import httpx

from app.config import Settings
from app.deribit.errors import (
    DeribitError,
    DeribitHTTPError,
    DeribitNetworkError,
    DeribitResponseError,
    DeribitTimeoutError,
)
from app.domain import Ticker

_INDEX_PRICE_METHOD = "public/get_index_price"


class DeribitClient:
    """Синхронный клиент Deribit с таймаутом, ретраями и типизированными ошибками.

    Клиент работает в Celery-воркере, поэтому синхронный. Ретраи — только для
    сетевых ошибок и 5xx: повторять 4xx (неверный параметр, запрещённый метод)
    бессмысленно, ответ не изменится.
    """

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        max_attempts: int = 3,
        backoff_seconds: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._max_attempts = max(1, max_attempts)
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=f"{base_url.rstrip('/')}/",
            timeout=timeout_seconds,
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings, **kwargs: Any) -> "DeribitClient":
        """Собрать клиент из настроек приложения."""
        return cls(
            base_url=settings.deribit_base_url,
            timeout_seconds=settings.deribit_timeout_seconds,
            **kwargs,
        )

    def __enter__(self) -> "DeribitClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Закрыть пул HTTP-соединений."""
        self._http.close()

    def fetch_index_price(self, ticker: Ticker) -> float:
        """Вернуть текущую index-цену инструмента."""
        payload = self._request(_INDEX_PRICE_METHOD, {"index_name": ticker.value})
        return self._parse_index_price(payload)

    def _request(self, method: str, params: dict[str, str]) -> dict[str, Any]:
        last_error: DeribitError | None = None
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._http.get(method, params=params)
            except httpx.TimeoutException as exc:
                last_error = DeribitTimeoutError(f"Deribit не ответил за отведённое время: {exc}")
            except httpx.RequestError as exc:
                last_error = DeribitNetworkError(f"Сетевая ошибка при запросе к Deribit: {exc}")
            else:
                if response.status_code >= 500:
                    last_error = DeribitHTTPError(response.status_code, response.text)
                elif response.status_code >= 300:
                    # 3xx и 4xx не ретраим: редирект без follow_redirects и
                    # клиентские ошибки сами не исправятся повтором.
                    raise DeribitHTTPError(response.status_code, response.text)
                else:
                    return self._decode_json(response)
            if attempt < self._max_attempts:
                self._sleep(self._backoff_seconds * 2 ** (attempt - 1))
        if last_error is None:  # pragma: no cover - защита от неверной конфигурации
            raise DeribitError("Deribit: запрос не выполнен")
        raise last_error

    @staticmethod
    def _decode_json(response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise DeribitResponseError(f"Deribit вернул не-JSON ответ: {exc}") from exc
        if not isinstance(payload, dict):
            raise DeribitResponseError("Deribit вернул JSON, который не является объектом")
        if "error" in payload:
            raise DeribitResponseError(f"Ошибка JSON-RPC Deribit: {payload['error']}")
        return payload

    @staticmethod
    def _parse_index_price(payload: dict[str, Any]) -> float:
        result = payload.get("result")
        if not isinstance(result, dict) or "index_price" not in result:
            raise DeribitResponseError("В ответе Deribit нет result.index_price")
        price = result["index_price"]
        if isinstance(price, bool) or not isinstance(price, int | float):
            raise DeribitResponseError(f"index_price не является числом: {price!r}")
        return float(price)
