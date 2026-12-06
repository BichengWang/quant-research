"""TD9 Setup closes and the long-only sizing rules used in the replay."""

from collections import deque
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import groupby
from math import floor, isfinite
from typing import Literal, Sequence

from .market import Bar

Period = Literal["daily", "weekly"]
Signal = Literal["buy", "sell"]


def signals_at_open(bars: Sequence[Bar], period: Period, lag: int = 4, count: int = 9) -> dict[date, Signal]:
    """Map completed setups to the following period's opening date.

    A setup is ``count`` consecutive closes below (buy) or above (sell) the close ``lag``
    periods earlier; TD9 is lag 4, count 9.
    """
    if lag < 1 or count < 1:
        raise ValueError("setup lag and count must be positive")
    if period not in ("daily", "weekly"):
        raise ValueError(f"unsupported TD9 period: {period}")

    def period_start(bar: Bar) -> date:
        if period == "daily":
            return bar.day
        return bar.day - timedelta(days=bar.day.weekday())

    out: dict[date, Signal] = {}
    closes: deque[float] = deque(maxlen=lag)
    pending: Signal | None = None
    up = down = 0
    for _, group in groupby(bars, key=period_start):
        last = first = next(group)
        if pending is not None:
            out[first.day] = pending
            pending = None
        for bar in group:
            last = bar
        close = last.adjusted_close
        if len(closes) == lag:
            lag_close = closes[0]
            up = up + 1 if close > lag_close else 0
            down = down + 1 if close < lag_close else 0
            if down == count:
                pending = "buy"
            elif up == count:
                pending = "sell"
        closes.append(close)
    return out


@dataclass(frozen=True, slots=True)
class Sizing:
    buy: float = 1.0
    sell: float = 0.10
    fixed_shares: int | None = None

    def __post_init__(self):
        if not all(isfinite(v) and 0 <= v <= 1 for v in (self.buy, self.sell)):
            raise ValueError("buy and sell fractions must be between 0 and 1")
        if self.fixed_shares is not None and self.fixed_shares <= 0:
            raise ValueError("fixed shares must be positive")

    def quantity(self, side: Signal, held: int, affordable: int) -> int:
        if self.fixed_shares is not None:
            if side == "sell":
                return held
            return min(self.fixed_shares, affordable) if held == 0 else 0
        if side == "buy":
            return floor(affordable * self.buy)
        return max(1, floor(held * self.sell)) if held and self.sell else 0
