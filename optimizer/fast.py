"""Array replay of ratio sizing that reproduces quant_research.engine.backtest.

The engine walks every session in Python. Here cash and shares change only on dividend and
signal sessions, so the event loop is short and the daily marks are vectorized. Fills, cash
and equity follow the same arithmetic as the engine; risk statistics differ only by float
summation order.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from math import floor, sqrt

import numpy as np

from quant_research.engine import Execution
from quant_research.market import Bar

METRICS = ("total_return", "benchmark_return", "cagr", "sharpe", "sortino", "alpha", "beta",
           "max_drawdown", "orders")
BUY, SELL = 1, 2


@dataclass(frozen=True, slots=True)
class Prices:
    days: list[date]
    open: np.ndarray
    close: np.ndarray
    adjusted: np.ndarray
    dividend: np.ndarray
    consecutive: np.ndarray  # False where the return from the previous bar spans a missing session

    @classmethod
    def from_bars(cls, bars: Sequence[Bar], session_index: Mapping[date, int] | None = None):
        days = [bar.day for bar in bars]
        consecutive = np.ones(len(bars), dtype=bool)
        if session_index is not None:
            consecutive[1:] = np.diff([session_index[day] for day in days]) == 1
        def column(name):
            return np.array([getattr(bar, name) for bar in bars], dtype=float)

        return cls(days, column("open"), column("close"), column("adjusted_close"),
                   column("dividend"), consecutive)

    def window(self, start: date, end: date) -> tuple[int, int]:
        """Half-open bar index range covering start..end inclusive."""
        return bisect_left(self.days, start), bisect_right(self.days, end)

    def events(self, signals: Mapping[date, str], a: int, b: int) -> list[tuple[int, float, int]]:
        """(bar index, dividend, side) for every session in [a, b) that can change cash or shares."""
        kinds = {int(i): 0 for i in np.flatnonzero(self.dividend[a:b]) + a}
        for i in range(a, b):
            side = signals.get(self.days[i])
            if side is not None:
                kinds[i] = BUY if side == "buy" else SELL
        return [(i, float(self.dividend[i]), kinds[i]) for i in sorted(kinds)]


def simulate(prices: Prices, events: list[tuple[int, float, int]], a: int, b: int,
             buy: float, sell: float, execution: Execution) -> tuple[float, ...]:
    """Start flat at bar a; return METRICS for the replay through bar b - 1.

    A replay that never holds stock has zero volatility; its Sharpe is reported as 0, not
    undefined, so that cross-sectional medians count names a setting leaves in cash.
    """
    fee, slippage = execution.fee, execution.slippage
    cash = execution.capital
    shares = orders = 0
    starts, cash_marks, share_marks = [a], [cash], [0]
    for i, dividend, side in events:
        cash += shares * dividend
        if side == BUY:
            price = float(prices.open[i]) + slippage
            quantity = floor(max(0, floor((cash - fee) / price)) * buy)
            if quantity:
                cash -= quantity * price + fee
                shares += quantity
                orders += 1
        elif side == SELL:
            quantity = max(1, floor(shares * sell)) if shares and sell else 0
            price = float(prices.open[i]) - slippage
            if quantity:
                if price <= 0 or cash + quantity * price <= fee:
                    raise ValueError(f"{prices.days[i]}: sell price and fees must leave positive cash")
                cash += quantity * price - fee
                shares -= quantity
                orders += 1
        starts.append(i)
        cash_marks.append(cash)
        share_marks.append(shares)
    lengths = np.diff(np.append(starts, b))
    equity = np.repeat(cash_marks, lengths) + np.repeat(share_marks, lengths) * prices.close[a:b]
    return _metrics(prices, equity, a, b, execution.capital, orders)


def hold(prices: Prices, a: int, b: int, capital: float = 1.0) -> tuple[float, ...]:
    """METRICS for the frictionless total-return benchmark itself (alpha 0, beta 1)."""
    initial = prices.open[a] * prices.adjusted[a] / prices.close[a]
    return _metrics(prices, capital * prices.adjusted[a:b] / initial, a, b, capital, 1)


def _metrics(prices: Prices, equity: np.ndarray, a: int, b: int, capital: float,
             orders: int) -> tuple[float, ...]:
    nan = float("nan")
    previous = np.empty_like(equity)
    previous[0] = capital
    previous[1:] = equity[:-1]
    adjusted = prices.adjusted[a:b]
    base = np.empty_like(adjusted)
    base[0] = prices.open[a] * adjusted[0] / prices.close[a]
    base[1:] = adjusted[:-1]
    observed = prices.consecutive[a:b].copy()
    observed[0] = True
    returns = (equity / previous - 1)[observed]
    market = (adjusted / base - 1)[observed]
    peak = np.maximum.accumulate(np.maximum(equity, capital))
    drawdown = float(np.max(1 - equity / peak))
    total = float(equity[-1] / capital - 1)
    benchmark = float(adjusted[-1] / base[0] - 1)
    years = (prices.days[b - 1] - prices.days[a]).days / 365.2425
    cagr = (1 + total) ** (1 / years) - 1 if years and total > -1 else nan
    sharpe = sortino = alpha = beta = nan
    if len(returns) > 1:
        average = float(returns.mean())
        volatility = float(returns.std(ddof=1))
        sharpe = sqrt(252) * average / volatility if volatility else 0.0
        downside = sqrt(float(np.mean(np.minimum(returns, 0.0) ** 2)))
        sortino = sqrt(252) * average / downside if downside else 0.0
        centered = market - market.mean()
        variance = float(centered @ centered)
        if variance:
            beta = float((returns - average) @ centered) / variance
            alpha = 252 * (average - beta * float(market.mean()))
    return total, benchmark, cagr, sharpe, sortino, alpha, beta, drawdown, orders
