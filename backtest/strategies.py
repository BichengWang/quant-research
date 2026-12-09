"""Strategies: parameter sets that turn a panel into dated target weights.

`weights(panel)` returns a frame indexed by the panel's sessions with one column per symbol. A
row is a decision made with data through that session's close and trades at the next open (see
`backtest.engine.run`); NaN rows keep the current holdings. Strategies must use only data up to
each row's date; `backtest.validation.lookahead` checks that by replaying on truncated panels.

Rebalance schedules decide at the last session of each period, so trades land on the first
session of the next one.
"""

from dataclasses import dataclass, field
from typing import Mapping, Protocol

import numpy as np
import pandas as pd

from quant_research.market import Bar
from quant_research.td9 import Period, Timed, signals_at_open

from .data import Panel

EVERY = {"day": None, "week": "W", "month": "M", "quarter": "Q", "year": "Y"}


class Strategy(Protocol):
    def weights(self, panel: Panel) -> pd.DataFrame: ...


def label(strategy) -> str:
    """`Name(param=value, ...)` from a dataclass strategy's fields."""
    params = ", ".join(f"{k}={v!r}" for k, v in vars_of(strategy).items())
    return f"{type(strategy).__name__}({params})"


def vars_of(strategy) -> dict:
    names = getattr(strategy, "__dataclass_fields__", {})
    return {k: getattr(strategy, k) for k in names}


def decision_days(days: pd.DatetimeIndex, every: str) -> np.ndarray:
    """True on the last session of each day, week, month, quarter or year."""
    if every not in EVERY:
        raise ValueError(f"every must be one of {', '.join(EVERY)}")
    if EVERY[every] is None:
        return np.ones(len(days), bool)
    periods = days.to_period(EVERY[every])
    return np.append(periods[1:] != periods[:-1], True)


def on(frame: pd.DataFrame, mask: np.ndarray) -> pd.DataFrame:
    """Keep the rows of `frame` where `mask` is True; NaN elsewhere."""
    return frame.where(pd.Series(mask, index=frame.index), axis=0)


def listed(panel: Panel) -> pd.DataFrame:
    """True where a symbol has an adjusted close on that session."""
    return panel.adjusted_close.notna()


@dataclass(frozen=True)
class BuyAndHold:
    """Buy fixed weights (default: equal) at the first open and never trade again."""
    weights_by_symbol: Mapping[str, float] | None = None

    def weights(self, panel: Panel) -> pd.DataFrame:
        out = pd.DataFrame(np.nan, index=panel.days, columns=panel.symbols)
        out.iloc[0] = fixed(panel, self.weights_by_symbol).iloc[0]
        return out


@dataclass(frozen=True)
class FixedWeights:
    """Rebalance to fixed weights (default: equal across listed symbols) every period."""
    weights_by_symbol: Mapping[str, float] | None = None
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        return on(fixed(panel, self.weights_by_symbol), decision_days(panel.days, self.every))


def fixed(panel: Panel, weights: Mapping[str, float] | None) -> pd.DataFrame:
    live = listed(panel)
    if weights is None:
        return live.div(live.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    unknown = set(weights) - set(panel.symbols)
    if unknown:
        raise ValueError(f"weights for symbols outside the panel: {', '.join(sorted(unknown))}")
    row = pd.Series(weights, dtype=float).reindex(panel.symbols, fill_value=0.0)
    return live.mul(row, axis=1).astype(float)


@dataclass(frozen=True)
class TrendFilter:
    """Faber (2007): hold each symbol's equal share while its adjusted close is above its moving average."""
    lookback: int = 200
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        price = panel.adjusted_close.ffill()
        above = price > price.rolling(self.lookback).mean()
        return on(above.astype(float) / len(panel.symbols), decision_days(panel.days, self.every))


@dataclass(frozen=True)
class TimeSeriesMomentum:
    """Moskowitz, Ooi and Pedersen (2012): the sign of each symbol's trailing return, sized to a volatility target.

    Each symbol gets `target_vol / realized volatility`, at most `max_weight`, divided by the number of
    symbols. With `long_only`, negative trends hold cash instead of a short.
    """
    lookback: int = 252
    vol_window: int = 63
    target_vol: float = 0.40
    max_weight: float = 2.0
    long_only: bool = False
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        price = panel.adjusted_close.ffill()
        trend = np.sign(price / price.shift(self.lookback) - 1)
        if self.long_only:
            trend = trend.clip(lower=0)
        volatility = panel.returns().rolling(self.vol_window).std() * np.sqrt(252)
        size = (self.target_vol / volatility).clip(upper=self.max_weight)
        return on((trend * size / len(panel.symbols)).fillna(0.0), decision_days(panel.days, self.every))


@dataclass(frozen=True)
class CrossSectionalMomentum:
    """Hold the `top` symbols by return from `lookback` to `skip` sessions ago, equally weighted.

    With `absolute`, a pick whose return is not positive holds cash instead (dual momentum).
    """
    lookback: int = 252
    skip: int = 21
    top: int = 3
    absolute: bool = True
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        if not 0 <= self.skip < self.lookback or self.top < 1:
            raise ValueError("need 0 <= skip < lookback and top >= 1")
        price = panel.adjusted_close.ffill()
        score = (price.shift(self.skip) / price.shift(self.lookback) - 1).where(listed(panel))
        rank = score.rank(axis=1, ascending=False, method="first")
        pick = rank <= self.top
        if self.absolute:
            pick &= score > 0
        return on(pick.astype(float) / self.top, decision_days(panel.days, self.every))


@dataclass(frozen=True)
class InverseVolatility:
    """Weights proportional to 1 / trailing volatility, summing to 1 across symbols with a full window."""
    window: int = 63
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        inverse = 1 / panel.returns().rolling(self.window).std()
        inverse = inverse.replace(np.inf, np.nan).where(listed(panel))
        return on(inverse.div(inverse.sum(axis=1), axis=0).fillna(0.0), decision_days(panel.days, self.every))


@dataclass(frozen=True)
class VolatilityTarget:
    """Scale another strategy's decisions to `target` annualized volatility, at most `max_leverage`.

    The forecast is sqrt(252 · w'Σw) with Σ the covariance of the last `window` daily returns.
    """
    inner: Strategy
    target: float = 0.10
    window: int = 63
    max_leverage: float = 2.0

    def weights(self, panel: Panel) -> pd.DataFrame:
        base = self.inner.weights(panel)
        returns = panel.returns().fillna(0.0).to_numpy()
        out = base.copy()
        for i in np.flatnonzero(base.notna().any(axis=1).to_numpy()):
            if i + 1 < self.window:
                out.iloc[i] = 0.0
                continue
            w = base.iloc[i].fillna(0.0).to_numpy()
            sigma = np.cov(returns[i + 1 - self.window:i + 1], rowvar=False, ddof=1)
            forecast = float(np.sqrt(max(252 * w @ np.atleast_2d(sigma) @ w, 0.0)))
            out.iloc[i] = w * (min(self.max_leverage, self.target / forecast) if forecast else 0.0)
        return out


@dataclass(frozen=True)
class TD9:
    """The repository's TD9 timed rule on each symbol, as an equal sleeve of the shared account.

    Each symbol runs `quant_research.td9.signals_at_open` and `Timed.targets` on its own bars; a
    sleeve's exposure is that target divided by the number of symbols. Each change re-sizes every
    sleeve to its current exposure.
    """
    period: Period = "weekly"
    lag: int = 4
    count: int = 9
    timed: Timed = field(default_factory=Timed)

    def weights(self, panel: Panel) -> pd.DataFrame:
        sleeves = {}
        for symbol in panel.symbols:
            rows = pd.concat([getattr(panel, f)[symbol] for f in ("open", "close", "adjusted_close", "dividend")],
                             axis=1).dropna()
            bars = [Bar(day.date(), *values) for day, values in zip(rows.index, rows.to_numpy())]
            changes = self.timed.targets(bars, signals_at_open(bars, self.period, self.lag, self.count), self.period)
            # Each change trades at a session's open, so it is decided at the previous session's close;
            # a change on the panel's first session can only be decided there and trades a session late.
            decided = {panel.days[max(panel.days.get_loc(pd.Timestamp(day)) - 1, 0)]: exposure
                       for day, exposure in changes.items()}
            sleeves[symbol] = pd.Series(decided, dtype=float)
        changes = pd.DataFrame(sleeves).reindex(columns=panel.symbols)
        held = changes.reindex(panel.days).ffill().fillna(0.0) / len(panel.symbols)
        return on(held, panel.days.isin(changes.index))


@dataclass(frozen=True)
class Optimized:
    """Weights from a skfolio portfolio optimizer refit on the trailing `window` sessions at each decision.

    `estimator` is any skfolio optimization estimator, for example `HierarchicalRiskParity()`,
    `MeanRisk()` (minimum variance), `RiskBudgeting()` or `NestedClustersOptimization()`; each
    decision fits a fresh clone on the daily returns of the symbols with a complete window. Symbols
    without one hold nothing; with fewer than two, the decision holds cash.
    """
    estimator: object
    window: int = 252
    every: str = "month"

    def weights(self, panel: Panel) -> pd.DataFrame:
        from sklearn.base import clone

        returns = panel.returns()
        out = pd.DataFrame(np.nan, index=panel.days, columns=panel.symbols)
        for i in np.flatnonzero(decision_days(panel.days, self.every)):
            out.iloc[i] = 0.0
            if i + 1 < self.window:
                continue
            sample = returns.iloc[i + 1 - self.window:i + 1]
            sample = sample.loc[:, sample.notna().all()]
            if sample.shape[1] < 2:
                continue
            fitted = clone(self.estimator).fit(sample)
            out.iloc[i] = pd.Series(fitted.weights_, index=sample.columns).reindex(panel.symbols, fill_value=0.0)
        return out
