"""Витрина на корне: одна HTML-страница, без JS и внешних ресурсов.

Задание просит REST API, и оно им остаётся — страница нужна только чтобы
открыть ссылку и сразу увидеть данные, а не JSON и не Swagger. График
рисуется на сервере обычным SVG, автообновление — мета-тегом refresh,
поэтому нет ни сборки, ни зависимостей на клиенте. В OpenAPI страница
не попадает: контракт API от неё не зависит.
"""

from datetime import UTC, datetime
from decimal import Decimal
from string import Template

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.api.deps import SessionDep
from app.db.models import PriceSnapshot
from app.domain import Ticker

router = APIRouter()

CHART_POINTS = 60  # сколько замеров рисуем в графике
TABLE_LIMIT = 12  # сколько строк показываем в таблице
REFRESH_SECONDS = 30

_WIDTH, _HEIGHT, _PAD = 560.0, 140.0, 8.0

_PAGE = Template("""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="$refresh">
<title>crypto-ticker-service — index-цены Deribit</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #12141a;
    --panel: #1a1d26;
    --line: #2a2f3c;
    --text: #e7e9ee;
    --muted: #8b93a7;
    --accent: #5ac8a0;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 40px 16px 64px;
    background: var(--bg); color: var(--text);
    font: 16px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  }
  main { max-width: 760px; margin: 0 auto; }
  h1 { margin: 0 0 6px; font-size: 26px; letter-spacing: -0.01em; }
  .sub { margin: 0 0 28px; color: var(--muted); }
  .cards {
    display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 12px; margin-bottom: 24px;
  }
  .card {
    background: var(--panel); border: 1px solid var(--line);
    border-radius: 12px; padding: 18px 20px;
  }
  .card .name {
    color: var(--muted); font-size: 13px;
    text-transform: uppercase; letter-spacing: 0.06em;
  }
  .card .value { margin-top: 6px; font-size: 28px; font-variant-numeric: tabular-nums; }
  .card .when { margin-top: 4px; color: var(--muted); font-size: 13px; }
  .card .none { margin-top: 6px; color: var(--muted); }
  .chart {
    background: var(--panel); border: 1px solid var(--line);
    border-radius: 12px; padding: 14px 16px 8px; margin-bottom: 24px;
  }
  .chart h3 {
    margin: 0; font-size: 14px; font-weight: 600;
    display: flex; justify-content: space-between; gap: 12px;
  }
  .chart h3 span { color: var(--muted); font-weight: 400; }
  .chart svg { display: block; width: 100%; height: auto; margin-top: 6px; }
  .chart .empty {
    color: var(--muted); font-size: 14px; padding: 26px 0 30px; text-align: center;
  }
  h2 { font-size: 16px; font-weight: 600; margin: 0 0 10px; }
  table {
    width: 100%; border-collapse: collapse; background: var(--panel);
    border: 1px solid var(--line); border-radius: 12px; overflow: hidden;
  }
  th, td {
    padding: 10px 14px; text-align: left;
    border-bottom: 1px solid var(--line); font-size: 14px;
  }
  th { color: var(--muted); font-weight: 500; }
  tr:last-child td { border-bottom: none; }
  td.price { font-variant-numeric: tabular-nums; }
  td.empty { color: var(--muted); text-align: center; padding: 22px 14px; }
  nav { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 26px; }
  nav a {
    color: var(--text); text-decoration: none; font-size: 14px;
    border: 1px solid var(--line); border-radius: 999px; padding: 8px 16px;
  }
  nav a:hover { border-color: var(--accent); color: var(--accent); }
  footer { margin-top: 26px; color: var(--muted); font-size: 13px; }
</style>
</head>
<body>
<main>
  <h1>crypto-ticker-service</h1>
  <p class="sub">Index-цены Deribit раз в минуту: PostgreSQL, Celery, FastAPI.</p>

  <div class="cards">$cards</div>
  $charts

  <h2>Последние замеры</h2>
  <table>
    <thead><tr><th>Тикер</th><th>Цена, USD</th><th>Время (UTC)</th></tr></thead>
    <tbody>$rows</tbody>
  </table>

  <nav>
    <a href="/docs">Swagger / OpenAPI</a>
    <a href="/prices/latest?ticker=btc_usd">/prices/latest</a>
    <a href="/prices?ticker=eth_usd&amp;limit=10">/prices</a>
    <a href="https://github.com/romanpalmin/crypto-ticker-service">GitHub</a>
  </nav>

  <footer>
    Страница обновляется каждые $refresh секунд. Время хранится UNIX timestamp
    (UTC), как требует задание.
  </footer>
</main>
</body>
</html>
""")


def _format_time(collected_at: int) -> str:
    """UNIX-секунды → читаемое время UTC (в базе и в API остаются секунды)."""
    return datetime.fromtimestamp(collected_at, UTC).strftime("%d.%m.%Y %H:%M:%S")


def _money(value: Decimal) -> str:
    """Цена с разделителем разрядов: 60,601.82 → 60 601.82."""
    return f"{value:,.2f}".replace(",", " ")


def _card(ticker: Ticker, snapshot: PriceSnapshot | None) -> str:
    name = ticker.value.upper().replace("_", " / ")
    if snapshot is None:
        return (
            '<div class="card">'
            f'<div class="name">{name}</div>'
            '<div class="none">данных пока нет</div>'
            "</div>"
        )
    return (
        '<div class="card">'
        f'<div class="name">{name}</div>'
        f'<div class="value">{_money(snapshot.price)}</div>'
        f'<div class="when">{_format_time(snapshot.collected_at)} UTC</div>'
        "</div>"
    )


def _point(
    index: int, total: int, price: Decimal, low: Decimal, high: Decimal
) -> tuple[float, float]:
    """Координаты точки в SVG: время по X, цена по Y (ось Y перевёрнута)."""
    step = (_WIDTH - 2 * _PAD) / (total - 1) if total > 1 else 0.0
    x = _PAD + index * step
    span = high - low
    # Плоский ряд (все цены равны) рисуем по центру, а не «у пола».
    ratio = 0.5 if span == 0 else float((price - low) / span)
    y = _HEIGHT - _PAD - ratio * (_HEIGHT - 2 * _PAD)
    return x, y


def _chart(ticker: Ticker, prices: list[Decimal]) -> str:
    """График цен одного тикера серверным SVG — на клиенте ничего не исполняется."""
    name = ticker.value.upper().replace("_", " / ")
    if len(prices) < 2:
        return (
            '<div class="chart">'
            f"<h3>{name}<span>график появится после двух замеров</span></h3>"
            '<div class="empty">Пока одного замера мало — подождите минуту.</div>'
            "</div>"
        )

    low, high = min(prices), max(prices)
    points = " ".join(
        f"{x:.1f},{y:.1f}"
        for x, y in (
            _point(index, len(prices), price, low, high)
            for index, price in enumerate(prices)
        )
    )
    last = prices[-1]
    span_note = f"{_money(low)} – {_money(high)}"
    return f"""<div class="chart">
<h3>{name}<span>последние {len(prices)} замеров: {span_note}</span></h3>
<svg viewBox="0 0 {_WIDTH:.0f} {_HEIGHT:.0f}" preserveAspectRatio="none" role="img"
     aria-label="Цена {ticker.value}: {_money(low)} – {_money(high)}">
  <polyline points="{points}" fill="none" stroke="#5ac8a0" stroke-width="2"
            stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke" />
</svg>
<h3><span>последняя: {_money(last)}</span></h3>
</div>"""


def _rows(snapshots: list[PriceSnapshot]) -> str:
    if not snapshots:
        return (
            '<tr><td class="empty" colspan="3">'
            "Первый замер появится в течение минуты: его делает Celery beat."
            "</td></tr>"
        )
    return "\n".join(
        "<tr>"
        f"<td>{snapshot.ticker}</td>"
        f'<td class="price">{_money(snapshot.price)}</td>'
        f"<td>{_format_time(snapshot.collected_at)}</td>"
        "</tr>"
        for snapshot in snapshots
    )


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(session: SessionDep) -> HTMLResponse:
    """Свежие цены по тикерам, графики и последние замеры."""
    newest_first = (
        select(PriceSnapshot)
        .order_by(PriceSnapshot.collected_at.desc(), PriceSnapshot.id.desc())
    )

    cards = []
    charts = []
    for ticker in Ticker:
        # Одна выборка на тикер: её первая строка — последняя цена для карточки,
        # остальные — точки графика. Карточка не зависит от TABLE_LIMIT и не
        # пропадает, если другой тикер «перебил» окно таблицы.
        rows = list(
            session.scalars(
                newest_first.where(PriceSnapshot.ticker == ticker.value).limit(CHART_POINTS)
            )
        )
        cards.append(_card(ticker, rows[0] if rows else None))
        charts.append(_chart(ticker, [row.price for row in rows][::-1]))

    return HTMLResponse(
        _PAGE.substitute(
            refresh=REFRESH_SECONDS,
            cards="".join(cards),
            charts="".join(charts),
            rows=_rows(list(session.scalars(newest_first.limit(TABLE_LIMIT)))),
        )
    )
