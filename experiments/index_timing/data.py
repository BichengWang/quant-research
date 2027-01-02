"""Daily closes for the index-timing studies, from Yahoo or local CSV files."""

import json
import math
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

# Explicit epoch bounds keep Yahoo's daily bars, since range=max can return quarterly bars.
START = -1325635200  # 1927-12-30
CACHE = Path(__file__).resolve().parents[2] / "data" / "index-timing"
EPOCH = date(1970, 1, 1)


def day_of(text):
    return (date(int(text[0:4]), int(text[5:7]), int(text[8:10])) - EPOCH).days


def date_of(day):
    return (EPOCH + timedelta(days=day)).isoformat()


def daily_closes(timestamps, quotes, offset):
    """Day numbers ascending with one close each, repeated sessions keeping the close listed last."""
    days, closes = [], []
    ordered = True
    for index, timestamp in enumerate(timestamps):
        close = quotes[index] if index < len(quotes) else None
        if not isinstance(close, (int, float)) or isinstance(close, bool) or not math.isfinite(close) or close <= 0:
            continue
        day = math.floor((timestamp + offset) / 86400)
        if days and day == days[-1]:
            closes[-1] = close
        else:
            if days and day < days[-1]:
                ordered = False
            days.append(day)
            closes.append(float(close))
    if ordered:
        return {"days": days, "closes": closes}
    sorted_days, sorted_closes = [], []
    for index in sorted(range(len(days)), key=lambda at: days[at]):
        if sorted_days and days[index] == sorted_days[-1]:
            sorted_closes[-1] = closes[index]
        else:
            sorted_days.append(days[index])
            sorted_closes.append(closes[index])
    return {"days": sorted_days, "closes": sorted_closes}


def parse_chart(payload):
    """Price-only closes of a Yahoo chart."""
    result = payload["chart"]["result"][0]
    return daily_closes(result["timestamp"], result["indicators"]["quote"][0]["close"], result["meta"].get("gmtoffset") or 0)


def download(symbol):
    period2 = int(time.time())
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}"
           f"?period1={START}&period2={period2}&interval=1d")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Yahoo returned {response.status} for {symbol}.")
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Yahoo returned {error.code} for {symbol}.") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Yahoo did not respond for {symbol}: {error.reason}") from error
    if not payload["chart"].get("result") or payload["chart"]["result"][0]["meta"].get("dataGranularity") != "1d":
        raise RuntimeError(f"Yahoo has no daily closes for {symbol}.")
    return parse_chart(payload)


def read_csv_file(path):
    header, *rows = path.read_text(encoding="utf-8").strip().splitlines()
    columns = header.split(",")
    date_at, close_at = columns.index("date"), columns.index("close")
    days, closes = [], []
    for row in rows:
        fields = row.split(",")
        try:
            close = float(fields[close_at])
        except (IndexError, ValueError):
            continue
        if not math.isfinite(close) or not close > 0:
            continue
        days.append(day_of(fields[date_at]))
        closes.append(close)
    return {"days": days, "closes": closes}


def write_cache(symbol, series):
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{symbol.replace('^', '_')}.csv"
    with path.open("w", encoding="utf-8") as file:
        file.write("date,close\n")
        for day, close in zip(series["days"], series["closes"]):
            file.write(f"{date_of(day)},{close!r}\n")


def load_history(symbol, data=None, through=None):
    if data:
        series = read_csv_file(Path(data) / f"{symbol.replace('^', '_')}.csv")
    else:
        path = CACHE / f"{symbol.replace('^', '_')}.csv"
        series = read_csv_file(path) if path.exists() else None
        if series is None or not through or series["days"][-1] < day_of(through):  # the cache may be too old
            series = download(symbol)
            write_cache(symbol, series)
    days, closes = series["days"], series["closes"]
    if through:
        last = day_of(through)
        kept = 0
        for index, day in enumerate(days):
            if day <= last:
                kept = index + 1
        days, closes = days[:kept], closes[:kept]
    return {"days": days, "closes": closes}
