"""Next-open orders, daily equity, and benchmark-relative risk metrics."""

from dataclasses import dataclass
from datetime import date
from math import floor, isfinite, sqrt
from statistics import covariance, fmean, stdev, variance
from typing import Callable, Mapping, NamedTuple, Sequence

from .market import Bar
from .td9 import Period, Signal, Sizing, Timed


@dataclass(frozen=True, slots=True)
class Execution:
    capital: float = 100_000.0
    fee: float = 1.0
    slippage: float = 0.01
    borrow_apr: float = 0.0  # simple annual rate charged on negative cash (a margin loan)

    def __post_init__(self):
        if not isfinite(self.capital) or self.capital <= 0:
            raise ValueError("initial capital must be positive and finite")
        if not all(isfinite(x) and x >= 0 for x in (self.fee, self.slippage, self.borrow_apr)):
            raise ValueError("fee, slippage and borrow rate must be finite and nonnegative")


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
    sortino: float | None  # mean over downside deviation below 0, annualized like Sharpe
    alpha: float | None
    beta: float | None
    orders: int

    @property
    def calmar(self) -> float:
        return self.cagr / self.max_drawdown if self.cagr is not None and self.max_drawdown else 0.0


# (bar, cash, shares) -> signed shares to trade at this bar's open; negative sells or shorts.
OrderRule = Callable[[Bar, float, int], int]


def ratio_orders(signals: Mapping[date, Signal], sizing: Sizing, execution: Execution) -> OrderRule:
    """Buy a fraction of affordable shares on buy setups; sell a fraction of held shares on sells."""
    def order(bar: Bar, cash: float, shares: int) -> int:
        side = signals.get(bar.day)
        if side == "buy":
            affordable = max(0, floor((cash - execution.fee) / (bar.open + execution.slippage)))
            return sizing.quantity(side, shares, affordable)
        if side == "sell":
            return -sizing.quantity(side, shares, 0)
        return 0
    return order


def exposure_orders(targets: Mapping[date, float], execution: Execution) -> OrderRule:
    """Trade to a target fraction of equity at each listed open.

    1 is fully invested, 0 is flat, and -1 is short shares worth the account's equity.
    """
    def order(bar: Bar, cash: float, shares: int) -> int:
        target = targets.get(bar.day)
        if target is None:
            return 0
        if not target:
            return -shares
        price = bar.open + (execution.slippage if target > 0 else -execution.slippage)
        equity = cash + shares * bar.open
        size = floor(abs(target) * max(0.0, equity - execution.fee) / price)
        return (size if target > 0 else -size) - shares
    return order


def strategy_orders(strategy: Sizing | Timed, bars: Sequence[Bar], signals: Mapping[date, Signal],
                    period: Period, execution: Execution) -> OrderRule:
    if isinstance(strategy, Timed):
        return exposure_orders(strategy.targets(bars, signals, period), execution)
    return ratio_orders(signals, strategy, execution)


def backtest(
    bars: Sequence[Bar], signals: Mapping[date, Signal], start: date, end: date,
    sizing: Sizing, execution: Execution, *, fills: list[Fill] | None = None,
    session_index: Mapping[date, int] | None = None,
) -> Summary:
    """Replay ratio sizing on TD9 signals from cash."""
    return simulate(bars, ratio_orders(signals, sizing, execution), start, end, execution,
                    fills=fills, session_index=session_index)


class Mark(NamedTuple):
    """One session's close: account equity, signed position value, and the one-session strategy
    and benchmark returns (None when the return spans a missing session)."""
    day: date
    equity: float
    position: float
    ret: float | None
    benchmark: float | None


def simulate(
    bars: Sequence[Bar], orders_at_open: OrderRule, start: date, end: date,
    execution: Execution, *, fills: list[Fill] | None = None,
    session_index: Mapping[date, int] | None = None, curve: list[Mark] | None = None,
) -> Summary:
    """Start flat. Credit dividends to overnight holders on the ex-date; short holders pay them.

    Negative cash is a margin loan: it accrues ``borrow_apr`` per calendar day held. A position
    that loses the account's equity raises ValueError; ``curve`` then ends with a -100% mark.
    """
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
        if cash < 0 and last is not None:
            cash += cash * execution.borrow_apr * (day - last).days / 365
        # A return spanning a missing mark is not a one-session observation.
        consecutive = last is None or session_index is None or session_index[day] == session_index[last] + 1
        last = day
        sessions += 1
        cash += shares * bar.dividend
        quantity = orders_at_open(bar, cash, shares)
        if quantity > 0:
            side, price = "buy", bar.open + execution.slippage
            cash -= quantity * price + execution.fee
            shares += quantity
        elif quantity < 0:
            side, price, quantity = "sell", bar.open - execution.slippage, -quantity
            if price <= 0 or cash + shares * price <= execution.fee:
                raise ValueError(f"{day}: sell price and fees must leave positive equity")
            cash += quantity * price - execution.fee
            shares -= quantity
        if quantity:
            orders += 1
            if fills is not None:
                fills.append(Fill(day, side, quantity, price))

        equity = cash + shares * bar.close
        market = bar.adjusted_close / previous_adjusted - 1
        if equity <= 0:
            if curve is not None:
                curve.append(Mark(day, 0.0, shares * bar.close, -1.0 if consecutive else None,
                                  market if consecutive else None))
            raise ValueError(f"{day}: the position lost the account's equity")
        if consecutive:
            returns.append(equity / nav - 1)
            benchmark.append(market)
        if curve is not None:
            curve.append(Mark(day, equity, shares * bar.close, returns[-1] if consecutive else None,
                              market if consecutive else None))
        previous_adjusted = bar.adjusted_close
        nav = equity
        peak = max(peak, nav)
        drawdown = max(drawdown, 1 - nav / peak)

    if first is None or last is None:
        raise ValueError(f"no price bars between {start} and {end}")
    total_return = nav / execution.capital - 1
    years = (last - first).days / 365.2425
    cagr = (1 + total_return) ** (1 / years) - 1 if years else None
    sharpe = sortino = alpha = beta = None
    if len(returns) > 1:
        average = fmean(returns)
        volatility = stdev(returns)
        if volatility:
            sharpe = sqrt(252) * average / volatility
        downside = sqrt(fmean([min(r, 0.0) ** 2 for r in returns]))
        if downside:
            sortino = sqrt(252) * average / downside
        market_variance = variance(benchmark)
        if market_variance:
            beta = covariance(returns, benchmark) / market_variance
            alpha = 252 * (average - beta * fmean(benchmark))
    return Summary(first, last, sessions, nav, shares, total_return,
                   previous_adjusted / initial_adjusted_open - 1, cagr, drawdown,
                   sharpe, sortino, alpha, beta, orders)
