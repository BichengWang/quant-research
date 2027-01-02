"""Daily OHLC inputs: local CSV first, optional Yahoo Finance download."""

import csv
import json
import math
import re
from dataclasses import dataclass, fields
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


@dataclass(frozen=True, slots=True)
class Bar:
    day: date
    open: float
    close: float
    adjusted_close: float
    dividend: float = 0.0

    def __post_init__(self):
        if not all(math.isfinite(x) and x > 0 for x in (self.open, self.close, self.adjusted_close)):
            raise ValueError(f"{self.day}: expected positive finite prices")
        if not math.isfinite(self.dividend) or self.dividend < 0:
            raise ValueError(f"{self.day}: expected a nonnegative finite dividend")


COLUMNS = tuple(field.name for field in fields(Bar))


def ticker(value: str) -> str:
    value = value.upper()
    if not re.fullmatch(r"[A-Z0-9^][A-Z0-9.^=-]{0,31}", value):
        raise ValueError(f"invalid ticker: {value!r}")
    return value


def load_csv(path: Path) -> list[Bar]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if not set(COLUMNS[:-1]).issubset(reader.fieldnames or ()):
            raise ValueError(f"{path}: CSV must have {', '.join(COLUMNS[:-1])} columns")
        bars = [
            Bar(date.fromisoformat(row["day"]), float(row["open"]), float(row["close"]),
                float(row["adjusted_close"]), float(row.get("dividend") or 0))
            for row in reader
        ]
    if not bars or any(a.day >= b.day for a, b in pairwise(bars)):
        raise ValueError(f"{path}: expected nonempty data with strictly increasing dates")
    return bars


def save_csv(path: Path, bars: list[Bar]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows((b.day, b.open, b.close, b.adjusted_close, b.dividend) for b in bars)


def yahoo_chart(symbol: str, start: date, end: date, events: str = "div") -> dict:
    """Return Yahoo's raw daily chart result (quotes, adjusted closes and `events`) through `end`."""
    if start > end:
        raise ValueError("start must not be after end")
    eastern = ZoneInfo("America/New_York")
    query = urlencode({
        "period1": int(datetime.combine(start, time.min, eastern).timestamp()),
        "period2": int(datetime.combine(end + timedelta(days=1), time.min, eastern).timestamp()),
        "interval": "1d",
        "events": events,
    })
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(ticker(symbol), safe='')}?{query}"
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as response:
        chart = json.load(response)["chart"]
    if not chart.get("result"):
        raise ValueError(f"{symbol}: {chart.get('error') or 'no price history returned'}")
    return chart["result"][0]


def fetch_yahoo(symbol: str, start: date, end: date) -> list[Bar]:
    """Fetch daily US equity bars with an inclusive end date and ex-date dividends."""
    return chart_bars(symbol, yahoo_chart(symbol, start, end), start, end)


def chart_bars(symbol: str, result: dict, start: date, end: date) -> list[Bar]:
    """The complete daily bars of a `yahoo_chart` result."""
    exchange = ZoneInfo(result["meta"]["exchangeTimezoneName"])

    def trading_day(timestamp):
        return datetime.fromtimestamp(timestamp, exchange).date()

    dividends = {}
    for event in result.get("events", {}).get("dividends", {}).values():
        day = trading_day(event["date"])
        dividends[day] = dividends.get(day, 0) + event["amount"]
    prices = result["indicators"]["quote"][0]
    adjusted = result["indicators"]["adjclose"][0]["adjclose"]
    bars = []
    for timestamp, o, c, adj in zip(result["timestamp"], prices["open"], prices["close"], adjusted, strict=True):
        day = trading_day(timestamp)
        if start <= day <= end and None not in (o, c, adj):
            bars.append(Bar(day, o, c, adj, dividends.get(day, 0)))
    if not bars:
        raise ValueError(f"{symbol}: no complete daily bars from {start} through {end}")
    return bars
