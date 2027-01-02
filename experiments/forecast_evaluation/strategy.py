"""Step 2, trade: turn forecasts into a target weight per stock and session.

The rules are fixed in docs/forecast-evaluation-protocol.md. A row of weights is decided at a session's close, from
what was public and priced by then, and trades at the next open. A row without changes is NaN: keep the holdings.

Results name this file's SHA-256 hash, so any edit here counts as another version of the strategy.
"""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import pandas as pd

from backtest.engine import Execution
from experiments.forecast_evaluation.forecasts import last_session

COSTS = Execution(fee=0.0, slippage=0.0, slippage_bps=10.0, short_fee_apr=0.01, fractional=True)
BAND = 0.005  # a position within this share of equity of its target is left alone


@dataclass(frozen=True)
class ForecastStrategy:
    """Long and short positions sized by expected return per unit of expected risk."""
    forecasts: tuple  # of `Tradable`
    cap: float = 0.05  # largest share of equity per stock
    gross: float = 1.0  # largest long plus short exposure
    risk_sessions: int = 63  # sessions of volatility before the entry
    min_risk_sessions: int = 20
    sized: bool = True  # False: every position at the cap

    def weights(self, panel) -> pd.DataFrame:
        days = [d.toordinal() for d in panel.days]
        column = {symbol: k for k, symbol in enumerate(panel.symbols)}
        closes = panel.close.to_numpy(float)
        steps = np.diff(np.log(panel.adjusted_close.to_numpy(float)), axis=0, prepend=np.nan) ** 2
        # The signal of each model on each stock: NaN without a live forecast, 0 for Hold.
        total, models = np.zeros_like(closes), np.zeros_like(closes)
        for (_, ticker), reports in self.by_source(days[-1]).items():
            k = column.get(ticker)
            if k is None:
                continue
            decided = [int(np.searchsorted(days, t.after, side="right")) - 1 for t in reports]
            for at, t in enumerate(reports):
                # The last report decided on a session is the one in force.
                first, stop = decided[at], decided[at + 1] if at + 1 < len(reports) else len(days)
                if first < 0 or first >= stop or t.problem:
                    continue
                stop = min(stop, last_session(days, t.forecast.day, t.forecast.horizon))
                if t.side:
                    reached = np.flatnonzero(t.side * (closes[first + 1: stop, k] - t.target) >= 0)
                    stop = first + 1 + reached[0] if len(reached) else stop
                size = self.size(t, steps[:, k], first, days) if t.side else 0.0
                if first < stop and size is not None:
                    total[first:stop, k] += t.side * size
                    models[first:stop, k] += 1
        weights = self.cap * np.divide(total, models, out=np.zeros_like(total), where=models > 0)
        exposure = np.abs(weights).sum(axis=1, keepdims=True)
        weights /= np.maximum(exposure / self.gross, 1)
        changed = np.append(np.abs(weights[:1]).sum(axis=1) > 0, np.abs(np.diff(weights, axis=0)).max(axis=1) > 1e-12)
        return pd.DataFrame(np.where(changed[:, None], weights, np.nan), index=panel.days, columns=panel.symbols)

    def by_source(self, last_day):
        """Public reports by model and ticker, oldest first."""
        sources = defaultdict(list)
        for t in self.forecasts:
            if t.after <= last_day:
                sources[t.forecast.model, t.forecast.ticker].append(t)
        return sources

    def size(self, t, steps, first, days):
        """Share of a full position: the expected return in units of expected risk, at most 1."""
        recent = steps[max(0, first - self.risk_sessions + 1): first + 1]
        recent = recent[np.isfinite(recent)]
        if len(recent) < self.min_risk_sessions or not recent.any():
            return None
        if not self.sized:
            return 1.0
        unit, count = t.forecast.horizon
        sessions = count if unit == "sessions" else count * (252 / 365.25 if unit == "days" else 21)
        return min(1.0, abs(t.expected) / (np.sqrt(recent.mean() * sessions)))
