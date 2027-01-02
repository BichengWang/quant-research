"""Prices every step shares: one Yahoo download per ticker, as a panel for trading and as closes with their splits."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from backtest.data import Panel
from experiments.forecast_evaluation.forecasts import Closes
from quant_research.market import chart_bars, yahoo_chart

FUNDS = ("SPY", "QQQ", "SOXX")
WARMUP = timedelta(days=300)  # calendar days before the first forecast, for beta and volatility
MAX_MISSING = 0.05  # share of tickers that may lack prices before the run fails


@dataclass(frozen=True)
class Market:
    panel: Panel  # sessions of the market
    closes: dict[str, Closes]


def last_session_day(now=None):
    """The latest day whose New York session has surely closed."""
    now = (now or datetime.now(UTC)).astimezone(ZoneInfo("America/New_York"))
    return now.date() if now.hour >= 17 else now.date() - timedelta(days=1)


def build(bars, splits=None):
    sessions = [b.day for b in bars[FUNDS[0]]]
    known = set(sessions)
    return Market(Panel.from_bars({t: [b for b in series if b.day in known] for t, series in bars.items()}, sessions),
                  {t: Closes([b.day.toordinal() for b in series], [b.close for b in series], (splits or {}).get(t, []))
                   for t, series in bars.items()})


def load(tickers, start, end):
    """Tickers Yahoo cannot serve are left out."""
    def one(ticker):
        for attempt in range(4):
            try:
                chart = yahoo_chart(ticker, start, end, events="div,splits")
                return ticker, chart, chart_bars(ticker, chart, start, end)
            except (OSError, ValueError, KeyError, TypeError) as error:
                problem = error
                time.sleep(2 ** attempt)
        print(f"no prices for {ticker}: {problem}")
        return ticker, None, None

    tickers = sorted(set(tickers) | set(FUNDS))
    with ThreadPoolExecutor(6) as pool:
        loaded = [item for item in pool.map(one, tickers) if item[1]]
    missing = len(tickers) - len(loaded)
    if missing > MAX_MISSING * len(tickers) or not set(FUNDS) <= {t for t, _, _ in loaded}:
        raise SystemExit(f"prices are missing for {missing} of {len(tickers)} tickers")
    splits = {ticker: [(datetime.fromtimestamp(s["date"], ZoneInfo(chart["meta"]["exchangeTimezoneName"])).date().toordinal(),
                        s["numerator"] / s["denominator"]) for s in chart.get("events", {}).get("splits", {}).values()]
              for ticker, chart, _ in loaded}
    return build({ticker: bars for ticker, _, bars in loaded}, splits)
