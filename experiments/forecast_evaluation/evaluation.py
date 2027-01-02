"""Step 3, evaluate: what the strategy earned, and what each ended forecast's stock did.

`replay` trades target weights in the repository's shared-cash engine (`backtest.engine`) after costs. `settle`
measures forecasts one by one, once every horizon they stated has passed. Neither judges: both return amounts.
"""

import bisect
import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from backtest.engine import Execution, Result, benchmark_returns, run
from experiments.forecast_evaluation.forecasts import Tradable, end_day, last_session

MARKET = "SPY"
COSTS = Execution(fee=0.0, slippage=0.0, slippage_bps=10.0, short_fee_apr=0.01, fractional=True)
BAND = 0.005  # a position within this share of equity of its target is left alone
BETA_SESSIONS, MIN_BETA_SESSIONS = 126, 60
RISK_SESSIONS, MIN_RISK_SESSIONS = 63, 20


@dataclass(frozen=True)
class Replay:
    """The strategy's account from its first trade, and funds bought at that same open and held."""
    result: Result
    bought: pd.Timestamp  # the last close before the first trade
    funds: dict[str, pd.Series]  # daily returns
    profit: pd.DataFrame  # each stock's daily profit as a share of the previous day's equity, after trading costs
    trades: pd.DataFrame  # one row per position from open to close


@dataclass(frozen=True, slots=True)
class Settled:
    """An ended forecast beside what happened."""
    source: Tradable
    end_day: int
    end: float
    daily: list[float]  # returns beyond beta x the market's, from the first close after the report
    risk: float | None  # expected standard deviation of the log price change over the horizon

    @property
    def forecast(self):
        return self.source.forecast

    @property
    def side(self):
        return self.source.side

    @property
    def expected(self):
        return self.source.expected

    @property
    def realized(self):
        """Log return from the report's price to the last close of the horizon."""
        return math.log(self.end / self.source.price)

    @property
    def month(self):
        return date.fromordinal(self.forecast.day).strftime("%Y-%m")

    @property
    def adjusted(self):
        return sum(self.daily) if self.daily else None


# ---------------------------------------------------------------- the strategy

def replay(weights, panel, funds=(), costs=COSTS, late=0):
    """Trade `weights` from cash; None when they never open a position. `late` delays every decision by sessions."""
    weights = weights.shift(late) if late else weights
    active = np.flatnonzero((weights.abs().sum(axis=1) > 0).to_numpy())
    if not len(active) or active[0] + 1 >= len(panel.days):
        return None
    start = panel.days[active[0] + 1]
    result = run(panel, weights, costs, start=start, benchmark=MARKET, band=BAND)
    profit, overnight = stock_profit(result, panel)
    return Replay(result, panel.days[active[0]], {name: benchmark_returns(panel, name, result.returns.index) for name in funds}, profit,
                  round_trips(result, profit, overnight))


def stock_profit(result, panel):
    """Each stock's daily profit ÷ the previous close's equity, and the part made before that day's trade, if any.

    Only the borrow fee is not assigned to a stock.
    """
    index, symbols = result.shares.index, result.shares.columns
    value = result.positions.to_numpy()
    flows, traded = np.zeros_like(value), np.full_like(value, np.nan)
    if len(result.trades):
        at = (index.get_indexer(result.trades["day"]), symbols.get_indexer(result.trades["symbol"]))
        np.add.at(flows, at, (result.trades["shares"] * result.trades["price"] + result.trades["cost"]).to_numpy(float))
        traded[at] = result.trades["price"].to_numpy(float)
    before = np.vstack([np.zeros(value.shape[1]), value[:-1]])
    held = np.vstack([np.zeros(value.shape[1]), result.shares.to_numpy()[:-1]])
    dividends = np.nan_to_num(panel.dividend.loc[index, symbols].to_numpy(float)) * held
    equity = np.append(result.capital, result.equity.to_numpy()[:-1])
    return tuple(pd.DataFrame(amount / equity[:, None], index=index, columns=symbols) for amount in (
        value - before - flows + dividends, np.nan_to_num(held * traded - before + dividends)))


def round_trips(result, profit, overnight):
    """Positions from open to close: side, sessions, average weight, and profit as a share of equity."""
    rows, days = [], result.shares.index
    weights, earned_by_day, overnight = result.weights.to_numpy(), profit.to_numpy(), overnight.to_numpy()
    for k, symbol in enumerate(result.shares.columns):
        sides = np.sign(result.shares[symbol].to_numpy())
        edges = np.flatnonzero(np.diff(sides, prepend=0))
        for n, first in enumerate(edges):
            if not sides[first]:
                continue
            stop = edges[n + 1] if n + 1 < len(edges) else len(days)  # the session whose open closed it
            earned = earned_by_day[first:stop, k].sum()
            if first and sides[first - 1]:  # a flip: the other side held overnight
                earned -= overnight[first, k]
            if stop < len(days):
                earned += overnight[stop, k] if sides[stop] else earned_by_day[stop, k]
            weight = np.abs(weights[first:stop, k]).mean()
            rows.append({"ticker": symbol, "side": int(sides[first]), "entry": days[first], "open": stop == len(days),
                         "exit": days[min(stop, len(days) - 1)], "sessions": int(stop - first), "weight": weight,
                         "profit": earned, "return": earned / weight if weight else 0.0})
    return pd.DataFrame(rows, columns=["ticker", "side", "entry", "open", "exit", "sessions", "weight", "profit", "return"])


# ---------------------------------------------------------------- forecast by forecast

def _daily_risk(closes, base):
    """Root mean square daily log return over the sessions ending at `base`."""
    first = max(1, base - RISK_SESSIONS + 1)
    if base - first + 1 < MIN_RISK_SESSIONS:
        return None
    return math.sqrt(sum(math.log(closes[i] / closes[i - 1]) ** 2 for i in range(first, base + 1)) / (base - first + 1)) or None


def _paired(stock, market, i):
    """The stock's and the market's return into session `i`; None when the market lacks a close."""
    before, after = market.get(stock.days[i - 1]), market.get(stock.days[i])
    return (stock.closes[i] / stock.closes[i - 1] - 1, after / before - 1) if before and after else None


def _beta(stock, market, base):
    """Market beta over the sessions ending at `base`, pulled a third of the way to 1 (Blume, 1975)."""
    pairs = [p for i in range(max(1, base - BETA_SESSIONS + 1), base + 1) if (p := _paired(stock, market, i))]
    if len(pairs) < MIN_BETA_SESSIONS:
        return 1.0
    own, other = (sum(column) / len(pairs) for column in zip(*pairs))
    spread = sum((m - other) ** 2 for _, m in pairs)
    return 1 / 3 + 2 / 3 * sum((s - own) * (m - other) for s, m in pairs) / spread if spread else 1.0


def settle(forecasts, closes):
    """Ended forecasts with a usable price, newest end first, and how many others there are by reason.

    Every close is final. A forecast ends with the last session of the longest horizon it stated.
    """
    settled, left_out = [], {}
    market = dict(zip(closes[MARKET].days, closes[MARKET].closes))
    for t in forecasts:
        f = t.forecast
        reason = t.problem if t.problem in ("written late", "no market price", "no rating", "no stated length of time",
                                            "price missing or misread") else None
        stock = closes.get(f.ticker)
        last = None if reason else last_session(stock.days, f.day, f.horizon)
        # A stock without the market's last bar may still get the one its horizon ends on.
        if last is not None and (last >= len(stock.days) or (last == len(stock.days) - 1
                                                             and stock.days[-1] < closes[MARKET].days[-1])):
            reason = "still open"
        if reason:
            left_out[reason] = left_out.get(reason, 0) + 1
            continue
        base = bisect.bisect_right(stock.days, f.day) - 1
        first = bisect.bisect_right(stock.days, max(f.day, f.made))  # the first close after the report
        daily = []
        if f.ticker != MARKET:
            beta = _beta(stock, market, base)
            daily = [own - beta * other for i in range(first + 1, last + 1) if (p := _paired(stock, market, i))
                     for own, other in (p,)]
        risk, sessions = _daily_risk(stock.closes, base), last - first + 1
        settled.append(Settled(t, stock.days[last] if f.horizon[0] == "sessions" else end_day(f.day, f.horizon),
                               stock.closes[last], daily, risk * math.sqrt(sessions) if risk and sessions > 0 else None))
    settled.sort(key=lambda s: (-s.end_day, -s.forecast.day, s.forecast.ticker, s.forecast.model))
    return settled, left_out
