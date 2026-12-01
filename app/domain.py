"""Доменные значения, общие для клиента, сервисов и API."""

from enum import StrEnum


class Ticker(StrEnum):
    """Инструменты, цены которых собирает сервис (index price Deribit)."""

    BTC_USD = "btc_usd"
    ETH_USD = "eth_usd"
