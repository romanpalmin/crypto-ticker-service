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

У всех методов обязательный query-параметр `ticker` (`btc_usd` или `eth_usd`).
`timestamp` в ответах — UNIX timestamp (UTC), как и в базе.

| Метод | Параметры | Описание |
|---|---|---|
| `GET /prices` | `ticker`, `limit` (1–5000, по умолчанию 500) | все сохранённые данные по тикеру, от свежих к старым |
| `GET /prices/latest` | `ticker` | последняя сохранённая цена; `404`, если данных по тикеру ещё нет |
| `GET /prices/history` | `ticker`, `from`, `to` (UNIX, границы включительно), `limit` (1–5000, по умолчанию 500) | цены за период; `422`, если `from > to` |

Ответ:

```json
{"ticker": "btc_usd", "price": 60601.82, "timestamp": 1796155338}
```

`422` также возвращается на отсутствующий `ticker` и на неизвестное значение
(например, `doge_usd`). Интерактивная документация — `/docs`.

## Запуск

_Раздел заполняется по мере готовности блоков._

## Design decisions

_Раздел заполняется на финальном блоке._
