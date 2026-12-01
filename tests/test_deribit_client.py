"""Тесты клиента Deribit на httpx.MockTransport — без живого API."""

from collections.abc import Callable

import httpx
import pytest

from app.deribit.client import DeribitClient
from app.deribit.errors import (
    DeribitHTTPError,
    DeribitNetworkError,
    DeribitResponseError,
    DeribitTimeoutError,
)
from app.domain import Ticker

BASE_URL = "https://deribit.test/api/v2"
INDEX_PRICE = 60731.91


def build_client(
    handler: Callable[[httpx.Request], httpx.Response],
    **kwargs: object,
) -> DeribitClient:
    """Клиент с поддельным транспортом и без реальных пауз между попытками."""
    return DeribitClient(
        base_url=BASE_URL,
        timeout_seconds=1.0,
        transport=httpx.MockTransport(handler),
        sleep=lambda _seconds: None,
        **kwargs,
    )


def test_fetch_index_price_builds_request_and_returns_float() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v2/public/get_index_price"
        assert request.url.params["index_name"] == "btc_usd"
        return httpx.Response(200, json={"result": {"index_price": INDEX_PRICE}})

    with build_client(handler) as client:
        assert client.fetch_index_price(Ticker.BTC_USD) == INDEX_PRICE


def test_retries_on_server_error_and_returns_price() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(500, text="internal error")
        return httpx.Response(200, json={"result": {"index_price": 1688.35}})

    with build_client(handler) as client:
        assert client.fetch_index_price(Ticker.ETH_USD) == 1688.35

    assert len(calls) == 2


def test_does_not_retry_on_client_error() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(404, text="not found")

    with build_client(handler) as client, pytest.raises(DeribitHTTPError) as error:
        client.fetch_index_price(Ticker.BTC_USD)

    assert error.value.status_code == 404
    assert len(calls) == 1


def test_timeout_is_wrapped_after_all_attempts() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ReadTimeout("deribit is slow", request=request)

    with build_client(handler) as client, pytest.raises(DeribitTimeoutError):
        client.fetch_index_price(Ticker.BTC_USD)

    assert len(calls) == 3


def test_network_error_is_wrapped_and_retried() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        raise httpx.ConnectError("connection refused", request=request)

    with build_client(handler) as client, pytest.raises(DeribitNetworkError):
        client.fetch_index_price(Ticker.BTC_USD)

    assert len(calls) == 3


def test_backoff_grows_between_attempts() -> None:
    delays: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    client = DeribitClient(
        base_url=BASE_URL,
        timeout_seconds=1.0,
        backoff_seconds=0.5,
        transport=httpx.MockTransport(handler),
        sleep=delays.append,
    )

    with client, pytest.raises(DeribitHTTPError):
        client.fetch_index_price(Ticker.BTC_USD)

    assert delays == [0.5, 1.0]


def test_non_json_response_is_wrapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>maintenance</html>")

    with build_client(handler) as client, pytest.raises(DeribitResponseError):
        client.fetch_index_price(Ticker.BTC_USD)


def test_jsonrpc_error_payload_is_wrapped() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"error": {"code": 10001, "message": "bad ticker"}})

    with build_client(handler) as client, pytest.raises(DeribitResponseError) as error:
        client.fetch_index_price(Ticker.BTC_USD)

    assert "JSON-RPC" in str(error.value)


def test_jsonrpc_error_wins_over_result() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "error": {"code": 10001, "message": "bad ticker"},
                "result": {"index_price": 1.0},
            },
        )

    with build_client(handler) as client, pytest.raises(DeribitResponseError):
        client.fetch_index_price(Ticker.BTC_USD)


@pytest.mark.parametrize("status_code", [301, 302])
def test_redirect_is_http_error_and_not_retried(status_code: int) -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status_code, headers={"Location": "/elsewhere"})

    with build_client(handler) as client, pytest.raises(DeribitHTTPError) as error:
        client.fetch_index_price(Ticker.BTC_USD)

    assert error.value.status_code == status_code
    assert len(calls) == 1


@pytest.mark.parametrize(
    "result",
    [
        {},
        {"index_price": "not-a-number"},
        {"index_price": None},
        {"index_price": True},
    ],
)
def test_missing_or_invalid_price_is_wrapped(result: dict[str, object]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"result": result})

    with build_client(handler) as client, pytest.raises(DeribitResponseError):
        client.fetch_index_price(Ticker.BTC_USD)
