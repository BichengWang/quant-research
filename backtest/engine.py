"""Shared-capital replay of target portfolio weights across many securities.

A strategy hands the engine a frame of target weights, one row per decision. A row dated at a
session's close trades at the next session's open; rows of NaN (or missing rows) keep the current
holdings. Weights are fractions of the account's equity at that open: 1 is fully invested, a
negative weight is a short, and weights that sum above 1 borrow cash. Each decision re-sizes every
tradable position to its target, so a weight of 0.5 means half the account at that open.

Fills follow `quant_research.engine`: whole shares (unless `fractional`), next-open prices moved
against the order by `slippage` dollars per share plus `slippage_bps`, `fee` dollars per order plus
`fee_bps` of traded value, cash dividends credited on the ex-date to overnight holders (shorts pay
them), and simple daily interest on borrowed cash. A single-security replay reproduces
`quant_research.engine.simulate` with `exposure_orders`.

A symbol without a bar on a session keeps its position at the last close and cannot trade. After
its last bar, a position is closed at that last close, moved by slippage, on the next session.
An account whose equity reaches zero stops there and reports the session in `wiped_out`.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from quant_research import engine as single

from .data import Panel, last_valid
from .metrics import summarize


@dataclass(frozen=True, slots=True)
class Execution(single.Execution):
    """`quant_research.engine.Execution` plus proportional costs, short and cash rates, and fractional shares."""
    fee_bps: float = 0.0  # basis points of traded value, per order
    slippage_bps: float = 0.0  # basis points of the open, on top of `slippage` dollars per share
    short_fee_apr: float = 0.0  # annual borrow fee on the value of shorted shares
    cash_apr: float = 0.0  # annual interest on positive cash
    fractional: bool = False

    def __post_init__(self):
        single.Execution.__post_init__(self)
        rates = (self.fee_bps, self.slippage_bps, self.short_fee_apr, self.cash_apr)
        if not all(np.isfinite(x) and x >= 0 for x in rates):
            raise ValueError("proportional costs and rates must be finite and nonnegative")


@dataclass(frozen=True)
class Result:
    equity: pd.Series  # account value at each close
    returns: pd.Series  # one-session returns of equity; the first is against starting capital
    cash: pd.Series
    shares: pd.DataFrame  # signed shares held after each close
    marks: pd.DataFrame  # price each position is valued at: the latest close
    turnover: pd.Series  # traded value at each open ÷ equity at that open
    trades: pd.DataFrame  # day, symbol, shares (signed), price, cost
    benchmark: pd.Series | None  # one-session returns of the benchmark over the same sessions
    capital: float
    wiped_out: pd.Timestamp | None = None

    @property
    def positions(self) -> pd.DataFrame:
        """Signed value of each position at each close."""
        return (self.shares * self.marks).fillna(0.0)

    @property
    def weights(self) -> pd.DataFrame:
        return self.positions.div(self.equity, axis=0)

    def summary(self) -> dict:
        weights = self.weights
        return summarize(self.returns, self.equity, self.capital, self.benchmark,
                         orders=len(self.trades), turnover=self.turnover,
                         gross=weights.abs().sum(axis=1), net=weights.sum(axis=1))


def run(panel: Panel, weights: pd.DataFrame, execution: Execution = Execution(), *,
        start=None, end=None, benchmark: str | pd.Series | None = None, band: float = 0.0) -> Result:
    """Replay `weights` from cash over the sessions from `start` through `end`.

    The first session trades the latest decision dated before it, so history before `start` can
    warm up a strategy. `band` skips a position whose weight is within that distance of its target
    (a full exit always trades). `benchmark` is a panel symbol, compared on its adjusted closes
    from the first session's adjusted open, or a series of one-session returns.
    """
    days = panel.days
    extra = weights.index.difference(days)
    if len(extra):
        raise ValueError(f"weights dated off the panel's sessions, e.g. {extra[0]}")
    unknown = weights.columns.difference(panel.open.columns)
    if len(unknown):
        raise ValueError(f"weights for symbols outside the panel: {', '.join(map(str, unknown))}")
    if band < 0:
        raise ValueError("band must be nonnegative")
    target = weights.reindex(index=days, columns=panel.symbols).to_numpy(float)
    decided = ~np.isnan(target).all(axis=1)
    if not np.isfinite(target[decided][~np.isnan(target[decided])]).all():
        raise ValueError("weights must be finite")

    first = int(days.searchsorted(pd.Timestamp(start))) if start is not None else 0
    stop = int(days.searchsorted(pd.Timestamp(end), side="right")) if end is not None else len(days)
    if first >= stop:
        raise ValueError("no sessions between start and end")

    opens, closes = panel.open.to_numpy(float), panel.close.to_numpy(float)
    dividends = np.nan_to_num(panel.dividend.to_numpy(float))
    final_bar = last_valid(panel.close)
    symbols = np.array(panel.symbols, dtype=object)
    x = execution
    n = len(symbols)

    cash = x.capital
    nav = x.capital
    held = np.zeros(n)
    mark = np.full(n, np.nan)
    previous = None
    wiped = None
    trades: list[tuple] = []  # per session with orders: (session, symbol indices, shares, prices, costs)
    rows: list[tuple] = []  # (cash, equity, return, turnover)
    held_rows, mark_rows = [], []

    earlier = np.flatnonzero(decided[:first])
    pending = int(earlier[-1]) if len(earlier) else None

    def trade(i, which, quantity, price):
        """Fill `quantity` shares of each symbol in `which` at `price`; return the value traded."""
        nonlocal cash
        value = np.abs(quantity) * price
        cost = x.fee + x.fee_bps / 1e4 * value
        cash -= quantity @ price + cost.sum()
        held[which] += quantity
        trades.append((i, which, quantity, price, cost))
        return value.sum()

    for i in range(first, stop):
        day = days[i]
        if previous is not None:
            span = (day - previous).days / 365
            if cash < 0:
                cash += cash * x.borrow_apr * span
            elif cash > 0:
                cash += cash * x.cash_apr * span
            short = held < 0
            if short.any():
                cash += (held[short] * mark[short]).sum() * x.short_fee_apr * span
        previous = day
        cash += held @ dividends[i]
        traded = 0.0

        gone = np.flatnonzero((final_bar < i) & (held != 0))
        if len(gone):
            slip = x.slippage + x.slippage_bps / 1e4 * mark[gone]
            traded += trade(i, gone, -held[gone], mark[gone] - np.sign(held[gone]) * slip)

        tradable = np.isfinite(opens[i]) & np.isfinite(closes[i])
        at_open = np.where(tradable, opens[i], mark)
        equity_open = cash + np.nansum(held * at_open)
        if pending is not None and equity_open > 0:
            w = np.nan_to_num(target[pending])
            o = opens[i]
            slip = x.slippage + x.slippage_bps / 1e4 * o
            buy, sell = o + slip, o - slip
            budget = max(0.0, equity_open - x.fee * np.count_nonzero(tradable & (w != 0)))
            with np.errstate(invalid="ignore", divide="ignore"):
                size = np.where(w > 0, buy * (1 + x.fee_bps / 1e4), sell)
                goal = w * budget / size
                current = held * at_open / equity_open
            if not x.fractional:
                goal = np.trunc(goal)
            goal = np.where(tradable, goal, held)
            if band:
                keep = (np.abs(w - current) < band) & ~((w == 0) & (held != 0))
                goal = np.where(keep, held, goal)
            which = np.flatnonzero(goal != held)
            if len(which):
                quantity = goal[which] - held[which]
                price = np.where(quantity > 0, buy[which], sell[which])
                if (price <= 0).any():
                    j = which[np.argmax(price <= 0)]
                    raise ValueError(f"{day.date()}: {symbols[j]} sells at a nonpositive price after slippage")
                traded += trade(i, which, quantity, price)
        pending = i if decided[i] else None

        mark = np.where(np.isfinite(closes[i]), closes[i], mark)
        equity = cash + np.nansum(held * mark)
        ret = equity / nav - 1
        rows.append((cash, equity, ret, traded / equity_open if equity_open > 0 else 0.0))
        held_rows.append(held.copy())
        mark_rows.append(mark.copy())
        if equity <= 0:
            wiped = day
            break
        nav = equity

    index = days[first:first + len(rows)]
    cash_col, equity_col, ret_col, turnover_col = (pd.Series(c, index=index) for c in zip(*rows))
    return Result(
        equity=equity_col.rename("equity"), returns=ret_col.rename("return"), cash=cash_col.rename("cash"),
        shares=pd.DataFrame(held_rows, index=index, columns=panel.symbols),
        marks=pd.DataFrame(mark_rows, index=index, columns=panel.symbols),
        turnover=turnover_col.rename("turnover"),
        trades=trade_frame(trades, days, symbols),
        benchmark=benchmark_returns(panel, benchmark, index), capital=x.capital, wiped_out=wiped)


def trade_frame(trades: list[tuple], days: pd.DatetimeIndex, symbols: np.ndarray) -> pd.DataFrame:
    columns = ["day", "symbol", "shares", "price", "cost"]
    if not trades:
        return pd.DataFrame(columns=columns)
    sessions, which, quantity, price, cost = zip(*trades)
    return pd.DataFrame({
        "day": days[np.repeat(sessions, [len(w) for w in which])],
        "symbol": symbols[np.concatenate(which)], "shares": np.concatenate(quantity),
        "price": np.concatenate(price), "cost": np.concatenate(cost)})


def benchmark_returns(panel: Panel, benchmark, index: pd.DatetimeIndex) -> pd.Series | None:
    if benchmark is None:
        return None
    if isinstance(benchmark, pd.Series):
        return benchmark.reindex(index).rename("benchmark")
    adjusted = panel.adjusted_close[benchmark].loc[index]
    if adjusted.isna().any():
        raise ValueError(f"benchmark {benchmark} has no price on {adjusted[adjusted.isna()].index[0].date()}")
    start = panel.open[benchmark].loc[index[0]] * adjusted.iloc[0] / panel.close[benchmark].loc[index[0]]
    returns = adjusted.pct_change()
    returns.iloc[0] = adjusted.iloc[0] / start - 1
    return returns.rename("benchmark")
