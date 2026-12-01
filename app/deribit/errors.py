"""Исключения клиента Deribit.

Наружу клиент не отдаёт сырые исключения httpx: вызывающий код различает
типы ошибок — таймаут, сеть, HTTP-статус, битый ответ.
"""


class DeribitError(Exception):
    """Базовая ошибка клиента Deribit."""


class DeribitTimeoutError(DeribitError):
    """Deribit не ответил за отведённый таймаут."""


class DeribitNetworkError(DeribitError):
    """Сетевая ошибка: соединение не установлено или оборвалось."""


class DeribitHTTPError(DeribitError):
    """Deribit ответил статусом не-2xx."""

    def __init__(self, status_code: int, body: str) -> None:
        super().__init__(f"Deribit вернул HTTP {status_code}: {body[:200]}")
        self.status_code = status_code
        self.body = body


class DeribitResponseError(DeribitError):
    """Ответ получен, но структура не та: ошибка JSON-RPC или нет index_price."""
