"""Source registry for the macro-regime study: probes, fetchers and point-in-time ``available`` dates.

Every fetcher returns the store's canonical frames: series ``date,value,available`` or prices
``date,open,high,low,close,adj_close,volume``.  ``fetch(since)`` may return rows before ``since``
(the caller's overlap window absorbs that); the cache decides what is genuinely new.

Availability is deliberately conservative: ALFRED first-release vintages for revised monthly/weekly
FRED series, and a documented lag for everything that has no vintage archive.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Safari/537.36")
TIMEOUT = 40
RETRY_DELAY = 1.0
FRED_API = "https://api.stlouisfed.org/fred/series/observations"
COT_API = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
CBOE_HISTORY = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/equitypc.csv"
CBOE_DAILY = "https://www.cboe.com/markets/us/options/market-statistics/daily?dt={}"
NAAIM_TABLE = "https://index.naaim.org/embeddable/table"
ALTAIR_BREADTH = "https://altairworld.com/api/market/breadth"
YAHOO_CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={start}&period2={end}" \
              "&interval=1d&includeAdjustedClose=true&events=div%2Csplits"


class SourceUnavailable(Exception):
    """The source is reachable but refuses anonymous access (or deliberately has no data)."""


class FetchError(RuntimeError):
    """Network/parse failure after the single retry."""


def price_key(symbol: str) -> str:
    """Store file key for a Yahoo symbol: ``^VIX`` -> ``_VIX``, ``HG=F`` -> ``HG_F``."""
    return symbol.replace("^", "_").replace("=", "_")


class _Throttle:
    def __init__(self, min_interval: float) -> None:
        self.interval = min_interval
        self.lock = threading.Lock()
        self.last = 0.0

    def wait(self) -> None:
        with self.lock:
            delay = self.last + self.interval - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            self.last = time.monotonic()


_FRED_THROTTLE = _Throttle(0.55)  # 120 req/min limit; stay just under it
_YAHOO_THROTTLE = _Throttle(0.4)  # Yahoo 429s on bursts
_YAHOO_HEADERS = {"User-Agent": "Mozilla/5.0"}  # long UA / gzip headers get 429
_CACHE: dict[str, tuple[float, bytes]] = {}


def _label(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return f"{parts.netloc}{parts.path}"


def _get(url: str, timeout: float = TIMEOUT, headers: dict | None = None) -> bytes:
    """GET with a browser UA and gzip; one retry for 429/5xx only."""
    last: Exception | None = None
    request_headers = headers or {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip"}
    for attempt in range(2):
        try:
            request = urllib.request.Request(url, headers=request_headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                raise SourceUnavailable(f"{_label(url)} returned 403 (anonymous access refused)") from exc
            last = FetchError(f"HTTP {exc.code} for {_label(url)}")
            if attempt == 0 and (exc.code == 429 or 500 <= exc.code < 600):
                time.sleep(RETRY_DELAY * 2 if exc.code == 429 else RETRY_DELAY)
                continue
            raise last from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = FetchError(f"{type(exc).__name__} for {_label(url)}: {exc}")
            if attempt == 0:
                time.sleep(RETRY_DELAY)
                continue
            raise last from exc
    raise last or FetchError(f"failed to fetch {_label(url)}")


def _cached_get(url: str, ttl: float = 120.0, headers: dict | None = None) -> bytes:
    now = time.monotonic()
    hit = _CACHE.get(url)
    if hit and now - hit[0] < ttl:
        return hit[1]
    raw = _get(url, headers=headers)
    _CACHE[url] = (now, raw)
    return raw


def _json(url: str, cached: bool = False, headers: dict | None = None) -> Any:
    raw = _cached_get(url, headers=headers) if cached else _get(url, headers=headers)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise FetchError(f"invalid JSON from {_label(url)}") from exc


def _next_business_day(values) -> pd.Series:
    return pd.Series(pd.to_datetime(values)) + pd.offsets.BDay(1)


_LAG_DAYS = {"daily": 1, "weekly": 7, "monthly": 40}


def _lag_available(values, frequency: str) -> pd.Series:
    dates = pd.Series(pd.to_datetime(values))
    if frequency == "daily":
        return dates + pd.offsets.BDay(1)
    return dates + pd.Timedelta(days=_LAG_DAYS[frequency])


def _series_frame(dates, values, available) -> pd.DataFrame:
    frame = pd.DataFrame({
        "date": pd.to_datetime(list(dates)),
        "value": pd.to_numeric(pd.Series(list(values)), errors="coerce"),
        "available": pd.to_datetime(list(available)),
    })
    frame = frame.dropna(subset=["date", "value", "available"]).drop_duplicates("date", keep="last")
    return frame.sort_values("date").reset_index(drop=True)


# --------------------------------------------------------------------------- FRED / ALFRED

def _fred_key() -> str:
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        # Fall back to the repo's gitignored .env; cache the value in the environment.
        env_file = Path(__file__).resolve().parents[2] / ".env"
        if env_file.is_file():
            for line in env_file.read_text().splitlines():
                name, sep, value = line.partition("=")
                if sep and name.strip() == "FRED_API_KEY":
                    key = value.strip().strip("'\"")
                    os.environ["FRED_API_KEY"] = key
    if not key:
        raise FetchError("FRED_API_KEY is not set (export it or add it to .env)")
    return key


def _fred_json(params: dict[str, str]) -> dict:
    query = {"api_key": _fred_key(), "file_type": "json", **params}
    _FRED_THROTTLE.wait()
    return _json(f"{FRED_API}?{urllib.parse.urlencode(query)}")


def _fred_rows(series_id: str, since: date | None, initial: bool) -> list[dict]:
    params = {"series_id": series_id, "limit": "100000", "sort_order": "asc"}
    if initial:
        params.update(output_type="4", realtime_start="1776-07-04", realtime_end="9999-12-31")
    if since is not None:
        params["observation_start"] = str(since)
    rows: list[dict] = []
    offset = 0
    while True:
        page = _fred_json({**params, "offset": str(offset)})
        observations = page.get("observations", [])
        rows.extend(observations)
        offset += len(observations)
        if not observations or offset >= int(page.get("count", 0)):
            return rows


def _fred_latest(series_id: str) -> date:
    page = _fred_json({"series_id": series_id, "limit": "12", "sort_order": "desc"})
    for row in page.get("observations", []):
        if row.get("value", ".") != ".":
            return datetime.strptime(row["date"], "%Y-%m-%d").date()
    raise FetchError(f"{series_id}: no observations upstream")


def _fred_frame(series_id: str, since: date | None, initial: bool, frequency: str) -> pd.DataFrame:
    rows = _fred_rows(series_id, since, initial)
    dates = [row["date"] for row in rows]
    values = [row["value"] for row in rows]
    if initial:
        available = pd.to_datetime(pd.Series([row.get("realtime_start") for row in rows]), errors="coerce")
        available = pd.Series(available).fillna(_lag_available(dates, frequency)).reset_index(drop=True)
    else:
        available = _lag_available(dates, frequency)
    return _series_frame(dates, values, available)


# --------------------------------------------------------------------------- CFTC COT (legacy futures only)

COT_CODES = {"ES": "13874A", "NQ": "209742"}  # E-mini S&P 500, E-mini Nasdaq-100
COT_FIELDS = ("report_date_as_yyyy_mm_dd,noncomm_positions_long_all,"
              "noncomm_positions_short_all,open_interest_all")


def _cot_url(code: str) -> str:
    query = {
        "$select": COT_FIELDS,
        "$where": f"cftc_contract_market_code='{COT_CODES.get(code, code)}'",
        "$order": "report_date_as_yyyy_mm_dd ASC",
        "$limit": "100000",
    }
    return f"{COT_API}?{urllib.parse.urlencode(query)}"


def _cot_rows(code: str) -> list[dict]:
    return _json(_cot_url(code), cached=True)


def _cot_frame(code: str, field: str) -> pd.DataFrame:
    rows = _cot_rows(code)
    dates = [row.get("report_date_as_yyyy_mm_dd") for row in rows]
    if field == "noncomm_net":
        values = [(int(row["noncomm_positions_long_all"]) - int(row["noncomm_positions_short_all"]))
                  if row.get("noncomm_positions_long_all") and row.get("noncomm_positions_short_all") else np.nan
                  for row in rows]
    else:
        values = [row.get("open_interest_all") for row in rows]
    dates = pd.to_datetime(pd.Series(dates), errors="coerce")
    available = dates + pd.offsets.BDay(4)  # Tuesday report, Friday release, Monday use
    return _series_frame(dates, values, available)


# --------------------------------------------------------------------------- Cboe equity put/call

def _cboe_history() -> pd.DataFrame:
    raw = _get(CBOE_HISTORY).decode("utf-8", "replace")
    rows = []
    header = False
    for row in csv.reader(io.StringIO(raw)):
        cells = [cell.strip() for cell in row]
        if not header:
            header = bool(cells) and cells[0].upper() == "DATE"
            continue
        if len(cells) < 5 or not cells[0]:
            continue
        try:
            day = datetime.strptime(cells[0], "%m/%d/%Y").date()
            rows.append((day, float(cells[4])))
        except ValueError:
            continue
    if not rows:
        raise FetchError("Cboe equity history CSV had no parseable rows")
    frame = pd.DataFrame(rows, columns=["date", "value"])
    frame = frame[frame.value > 0]
    available = _next_business_day(frame.date)
    return _series_frame(frame.date, frame.value, available)


def _cboe_day(day: date) -> tuple[date, float] | None:
    try:
        text = _get(CBOE_DAILY.format(day.isoformat())).decode("utf-8", "replace").replace('\\"', '"')
    except SourceUnavailable:
        raise
    except FetchError:
        return None
    selected = re.search(r'"selectedDate":"(\d{4}-\d{2}-\d{2})"', text)
    ratio = re.search(r'"name":"EQUITY PUT/CALL RATIO","value":"([0-9.]+)"', text)
    if not selected or not ratio or selected.group(1) != day.isoformat():
        return None  # holiday / page clamped to another session
    return day, float(ratio.group(1))


def _cboe_daily(start: date, end: date) -> pd.DataFrame:
    days = [stamp.date() for stamp in pd.bdate_range(start, end)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_cboe_day, days))
    rows = [item for item in results if item is not None]
    if not rows:
        raise FetchError("Cboe daily statistics page returned no ratios")
    frame = pd.DataFrame(rows, columns=["date", "value"])
    return _series_frame(frame.date, frame.value, _next_business_day(frame.date))


def _cboe_latest() -> date:
    text = _get(CBOE_DAILY.format("")).decode("utf-8", "replace").replace('\\"', '"')
    match = re.search(r'"selectedDate":"(\d{4}-\d{2}-\d{2})"', text)
    if not match:
        raise FetchError("Cboe daily statistics page has no selectedDate")
    return datetime.strptime(match.group(1), "%Y-%m-%d").date()


# --------------------------------------------------------------------------- NAAIM

def _naaim_rows() -> list[tuple[date, float]]:
    html = _get(NAAIM_TABLE).decode("utf-8", "replace")
    rows = []
    for stamp, value in re.findall(
            r"<tr>\s*<td>\s*(\d{2}/\d{2}/\d{4})\s*</td>\s*<td[^>]*>\s*(-?[0-9.]+)\s*</td>", html):
        try:
            rows.append((datetime.strptime(stamp, "%m/%d/%Y").date(), float(value)))
        except ValueError:
            continue
    if not rows:
        raise FetchError("NAAIM table had no parseable rows")
    return rows


def _naaim_frame() -> pd.DataFrame:
    rows = _naaim_rows()
    frame = pd.DataFrame(rows, columns=["date", "value"])
    # The public page is three months behind the member feed; keep that delay in ``available``.
    available = pd.to_datetime(frame.date) + pd.Timedelta(days=91)
    return _series_frame(frame.date, frame.value, available)


# --------------------------------------------------------------------------- Altair breadth

def _breadth_days() -> list[dict]:
    payload = _json(ALTAIR_BREADTH, cached=True)
    days = payload.get("days") or []
    if not days:
        raise FetchError("Altair breadth payload has no days")
    return days


def _breadth_frame(field: str) -> pd.DataFrame:
    days = _breadth_days()
    dates = [row.get("date") for row in days]
    values = [row.get(field) for row in days]
    available = _next_business_day(dates)
    return _series_frame(dates, values, available)


# --------------------------------------------------------------------------- Yahoo prices

def _yahoo_chart(symbol: str, start: int, end: int) -> dict:
    url = YAHOO_CHART.format(symbol=urllib.parse.quote(symbol, safe=""), start=start, end=end)
    _YAHOO_THROTTLE.wait()
    payload = _json(url, headers=_YAHOO_HEADERS)
    chart = payload.get("chart") or {}
    if chart.get("error") or not chart.get("result"):
        raise FetchError(f"Yahoo chart error for {symbol}: {chart.get('error')}")
    return chart["result"][0]


def _yahoo_dates(timestamps) -> pd.DatetimeIndex:
    index = pd.to_datetime(timestamps, unit="s", utc=True).tz_convert("America/New_York")
    return index.tz_localize(None).normalize()


def _yahoo_frame(symbol: str, since: date | None) -> pd.DataFrame:
    start = 0 if since is None else int(pd.Timestamp(since).timestamp())
    end = int((pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=1)).timestamp())
    result = _yahoo_chart(symbol, start, end)
    timestamps = result.get("timestamp") or []
    quote = (result.get("indicators", {}).get("quote") or [{}])[0]
    adj = (result.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose")
    dates = _yahoo_dates(timestamps)
    close = pd.Series(quote.get("close", []), dtype=float)
    frame = pd.DataFrame({
        "date": dates,
        "open": quote.get("open"),
        "high": quote.get("high"),
        "low": quote.get("low"),
        "close": close,
        "adj_close": pd.Series(adj, dtype=float) if adj is not None else close,
        "volume": quote.get("volume"),
    })
    frame["volume"] = frame["volume"].fillna(0)
    frame = frame.dropna(subset=["date", "close", "adj_close"])
    frame = frame.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    if frame.empty:
        raise FetchError(f"Yahoo returned no bars for {symbol}")
    return frame[["date", "open", "high", "low", "close", "adj_close", "volume"]]


def _yahoo_latest(symbol: str) -> date:
    _YAHOO_THROTTLE.wait()
    result = _json(f"https://query1.finance.yahoo.com/v8/finance/chart/"
                   f"{urllib.parse.quote(symbol, safe='')}?range=5d&interval=1d&includeAdjustedClose=true",
                   headers=_YAHOO_HEADERS)
    chart = result.get("chart") or {}
    if not chart.get("result"):
        raise FetchError(f"Yahoo chart error for {symbol}")
    stamps = chart["result"][0].get("timestamp") or []
    if not stamps:
        raise FetchError(f"Yahoo returned no bars for {symbol}")
    return _yahoo_dates([stamps[-1]])[0].date()


# --------------------------------------------------------------------------- Source classes

@dataclass
class Source:
    id: str
    kind: str = "series"
    frequency: str = "daily"
    required: bool = False
    max_staleness: int = 5
    note: str = ""

    def probe(self) -> date | None:
        raise NotImplementedError

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        raise NotImplementedError


@dataclass
class FredSource(Source):
    series_id: str = ""
    initial: bool = False

    def probe(self) -> date:
        return _fred_latest(self.series_id)

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        return _fred_frame(self.series_id, since, self.initial, self.frequency)


@dataclass
class CotSource(Source):
    code: str = ""
    field: str = "noncomm_net"

    def probe(self) -> date:
        rows = _cot_rows(self.code)
        if not rows:
            raise FetchError(f"COT {self.code}: no rows")
        return pd.Timestamp(rows[-1]["report_date_as_yyyy_mm_dd"]).date()

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        frame = _cot_frame(self.code, self.field)
        if since is not None:
            frame = frame[frame.date >= pd.Timestamp(since)]
        return frame.reset_index(drop=True)


@dataclass
class NaaimSource(Source):
    def probe(self) -> date:
        return max(stamp for stamp, _ in _naaim_rows())

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        return _naaim_frame()


@dataclass
class PutCallSource(Source):
    def probe(self) -> date:
        return _cboe_latest()

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        history = _cboe_history()
        today = date.today()
        start = today - timedelta(days=14) if since is None else max(since, today - timedelta(days=45))
        recent = _cboe_daily(start, today) if start <= today else history.iloc[0:0]
        frame = pd.concat([history, recent], ignore_index=True)
        frame = frame.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
        return frame


@dataclass
class AltairSource(Source):
    field: str = "all"
    note: str = "forward-only snapshots; history comes from the endpoint's own days array"

    def probe(self) -> date:
        return max(pd.Timestamp(row["date"]).date() for row in _breadth_days())

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        return _breadth_frame(self.field)


@dataclass
class YahooSource(Source):
    kind: str = "prices"

    def probe(self) -> date:
        return _yahoo_latest(self.id)

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        return _yahoo_frame(self.id, since)


@dataclass
class AaiiSource(Source):
    note: str = "AAII blocks automated access; not part of the study data"

    def probe(self) -> date | None:
        try:
            _get("https://www.aaii.com/sentimentsurvey")
        except SourceUnavailable as exc:
            raise SourceUnavailable(f"AAII unavailable: {exc}") from exc
        raise SourceUnavailable("AAII reachable but the survey is not enabled in this gate")

    def fetch(self, since: date | None = None) -> pd.DataFrame:
        raise SourceUnavailable("AAII is probe-only in this gate")


def _fred_source(source_id: str, series_id: str | None = None, frequency: str = "daily",
                 required: bool = False, initial: bool = False, stale: int | None = None,
                 note: str = "") -> FredSource:
    default = {"daily": 5, "weekly": 10, "monthly": 65}[frequency]
    return FredSource(id=source_id, series_id=series_id or source_id, frequency=frequency,
                      required=required, max_staleness=stale or default, initial=initial, note=note)


def _build_sources() -> list[Source]:
    sources: list[Source] = [
        _fred_source("BAA10Y", required=True),
        _fred_source("HYOAS", "BAMLH0A0HYM2", stale=10,
                     note="ICE BofA high yield; FRED keeps only ~3 years"),
        _fred_source("VIXCLS", required=True),
        _fred_source("T10Y3M", required=True),
        _fred_source("T10Y2Y"),
        _fred_source("DFF", required=True),
        _fred_source("UNRATE", frequency="monthly", required=True, initial=True),
        _fred_source("SAHMREALTIME", frequency="monthly"),
        _fred_source("ICSA", frequency="weekly", required=True, initial=True),
        _fred_source("CCSA", frequency="weekly"),
        _fred_source("PERMIT", frequency="monthly", initial=True),
        _fred_source("HOUST", frequency="monthly", initial=True),
        _fred_source("WEI", frequency="weekly"),
        _fred_source("CPIAUCSL", frequency="monthly", initial=True),
        _fred_source("PPIACO", frequency="monthly", initial=True),
        _fred_source("RSAFS", frequency="monthly", initial=True),
        _fred_source("TOTALSA", frequency="monthly"),
        _fred_source("NFCI", frequency="weekly"),
        _fred_source("UMCSENT", frequency="monthly"),
        _fred_source("INDPRO", frequency="monthly", initial=True,
                     note="ISM PMI stand-in (ISM is not free)"),
        NaaimSource(id="NAAIM", frequency="weekly", max_staleness=100,
                    note="free feed is 3-month delayed"),
        PutCallSource(id="PUTCALL_EQUITY", max_staleness=5,
                      note="history CSV ends 2019-10-04; recent daily snapshots leave a gap"),
        CotSource(id="COT_ES_NONCOMM_NET", frequency="weekly", max_staleness=8, code="ES"),
        CotSource(id="COT_NQ_NONCOMM_NET", frequency="weekly", max_staleness=8, code="NQ"),
        CotSource(id="COT_ES_OI", frequency="weekly", max_staleness=8, code="ES", field="oi"),
        CotSource(id="COT_NQ_OI", frequency="weekly", max_staleness=8, code="NQ", field="oi"),
        AaiiSource(id="AAII_BULL_BEAR", frequency="weekly", max_staleness=100),
        AltairSource(id="ALTAIR_BREADTH_SPX", field="all", note="S&P 500 % above 20-day SMA"),
        AltairSource(id="ALTAIR_BREADTH_NDX", field="nasdaq100", note="Nasdaq-100 % above 20-day SMA"),
        AltairSource(id="ALTAIR_BREADTH_SOX", field="sox", note="SOX % above 20-day SMA"),
    ]
    for symbol in ("SPY", "QQQ", "RSP", "IWM", "HYG", "IEF", "LQD", "TLT", "GLD",
                   "XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY", "XLC", "XLRE",
                   "^VIX", "^VIX3M", "HG=F", "GC=F", "CL=F"):
        sources.append(YahooSource(id=symbol, required=symbol in {"SPY", "QQQ"},
                                   max_staleness=3 if symbol in {"SPY", "QQQ"} else 5))
    return sources


SOURCES: dict[str, Source] = {source.id: source for source in _build_sources()}
