# crypto-ticker-service

![CI](https://github.com/romanpalmin/crypto-ticker-service/actions/workflows/ci.yml/badge.svg)

Сервис раз в минуту забирает index-цены `btc_usd` и `eth_usd` с публичного API
[Deribit](https://docs.deribit.com/), сохраняет их в PostgreSQL и отдаёт через
REST API на FastAPI.

> Тестовое задание. Статус: в разработке.

## Стек

- Python 3.13+, FastAPI, SQLAlchemy 2, PostgreSQL
- Celery (worker + beat), Redis как брокер
- httpx, pytest, ruff
- Docker Compose

## API

| Метод | Описание |
|---|---|
| `GET /prices?ticker=btc_usd` | все сохранённые данные по тикеру |
| `GET /prices/latest?ticker=btc_usd` | последняя сохранённая цена |
| `GET /prices/history?ticker=btc_usd&from=…&to=…` | цены с фильтром по дате |

## Запуск

_Раздел заполняется по мере готовности блоков._

## Design decisions

_Раздел заполняется на финальном блоке._
