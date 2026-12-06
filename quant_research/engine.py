"""Next-open orders, daily equity, and benchmark-relative risk metrics."""

from dataclasses import dataclass
from datetime import date
from math import floor, isfinite, sqrt
from statistics import covariance, fmean, stdev, variance
from typing import Mapping, Sequence

from .market import Bar
from .td9 import Signal, Sizing


@dataclass(frozen=True, slots=True)
class Execution:
    capital: float = 100_000.0
    fee: float = 1.0
    slippage: float = 0.01

    def __post_init__(self):
        if not isfinite(self.capital) or self.capital <= 0:
            raise ValueError("initial capital must be positive and finite")
        if not all(isfinite(x) and x >= 0 for x in (self.fee, self.slippage)):
            raise ValueError("fee and slippage must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class Fill:
    day: date
    side: Signal
    shares: int
    price: float


@dataclass(frozen=True, slots=True)
class Summary:
    first_day: date
    last_day: date
    sessions: int
    final_equity: float
    final_shares: int
    total_return: float
    benchmark_return: float
    cagr: float | None
    max_drawdown: float
    sharpe: float | None
    alpha: float | None
    beta: float | None
    orders: int

    @property
    def calmar(self) -> float:
        return self.cagr / self.max_drawdown if self.cagr is not None and self.max_drawdown else 0.0


def backtest(
    bars: Sequence[Bar], signals: Mapping[date, Signal], start: date, end: date,
    sizing: Sizing, execution: Execution, *, fills: list[Fill] | None = None,
    session_index: Mapping[date, int] | None = None,
) -> Summary:
    """Start flat. Credit dividends to overnight holders on the ex-date."""
    if start > end:
        raise ValueError("start must not be after end")
    cash = nav = peak = execution.capital
    shares = orders = 0
    sessions = 0
    drawdown = 0.0
    first = last = None
    initial_adjusted_open = previous_adjusted = 0.0
    returns: list[float] = []
    benchmark: list[float] = []

    for bar in bars:
        day = bar.day
        if day < start:
            continue
        if day > end:
            break
        if first is None:
            first = day
            initial_adjusted_open = bar.open * bar.adjusted_close / bar.close
            previous_adjusted = initial_adjusted_open
        # A return spanning a missing mark is not a one-session observation.
        consecutive = last is None or session_index is None or session_index[day] == session_index[last] + 1
        last = day
        sessions += 1
        cash += shares * bar.dividend
        side = signals.get(day)
        quantity = 0
        if side == "buy":
            price = bar.open + execution.slippage
            affordable = max(0, floor((cash - execution.fee) / price))
            quantity = sizing.quantity(side, shares, affordable)
            if quantity:
                cash -= quantity * price + execution.fee
                shares += quantity
        elif side == "sell":
            quantity = sizing.quantity(side, shares, 0)
            price = bar.open - execution.slippage
            if quantity:
                if price <= 0 or cash + quantity * price <= execution.fee:
                    raise ValueError(f"{day}: sell price and fees must leave positive cash")
                cash += quantity * price - execution.fee
                shares -= quantity
        if side is not None and quantity:
            orders += 1
            if fills is not None:
                fills.append(Fill(day, side, quantity, price))

        equity = cash + shares * bar.close
        if consecutive:
            returns.append(equity / nav - 1)
            benchmark.append(bar.adjusted_close / previous_adjusted - 1)
        previous_adjusted = bar.adjusted_close
        nav = equity
        peak = max(peak, nav)
        drawdown = max(drawdown, 1 - nav / peak)

    if first is None or last is None:
        raise ValueError(f"no price bars between {start} and {end}")
    total_return = nav / execution.capital - 1
    years = (last - first).days / 365.2425
    cagr = (1 + total_return) ** (1 / years) - 1 if years else None
    sharpe = alpha = beta = None
    if len(returns) > 1:
        average = fmean(returns)
        volatility = stdev(returns)
        if volatility:
            sharpe = sqrt(252) * average / volatility
        market_variance = variance(benchmark)
        if market_variance:
            beta = covariance(returns, benchmark) / market_variance
            alpha = 252 * (average - beta * fmean(benchmark))
    return Summary(first, last, sessions, nav, shares, total_return,
                   previous_adjusted / initial_adjusted_open - 1, cagr, drawdown,
                   sharpe, alpha, beta, orders)
