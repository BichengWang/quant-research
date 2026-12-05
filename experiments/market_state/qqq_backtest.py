"""Replay frozen QQQ candle forecasts in Backtrader and verify every fill and mark."""

import argparse
import math
from pathlib import Path

import backtrader as bt
import numpy as np
import pandas as pd


INITIAL_CASH = 100_000.0
ENTRY_BPS = 5.0
POLICIES = ("forecast", "always_enter", "buy_hold")


def prepare(bars):
    bars = bars.copy().reset_index(drop=True)
    if bars.empty:
        raise ValueError("no bars to replay")
    if "symbol" in bars and not bars.symbol.eq("QQQ").all():
        raise ValueError("expected only QQQ bars")
    bars["session"] = pd.to_datetime(bars.session).dt.normalize()
    if not np.isfinite(bars[["open", "close"]]).all().all() or (bars[["open", "close"]] <= 0).any().any():
        raise ValueError("execution prices must be positive and finite")
    if bars.expected_return.dropna().isin([np.inf, -np.inf]).any():
        raise ValueError("nonfinite expected return")
    bars["eligible"] = bars.expected_return.notna()
    if not bars.eligible.any():
        raise ValueError("no scored targets")
    if "stock_splits" in bars and not bars.stock_splits.isin([0, 1]).all():
        raise ValueError("replay requires prices and distributions on a consistent split basis")
    if "target_open_time" in bars:
        for field in ("target_open_time", "target_close_time", "asof"):
            if not isinstance(bars[field].dtype, pd.DatetimeTZDtype):
                raise ValueError(f"{field} must be a timezone-aware timestamp")
        start = pd.to_datetime(bars.target_open_time, utc=True)
        end = pd.to_datetime(bars.target_close_time, utc=True)
        decision = pd.to_datetime(bars["asof"], utc=True)
        if not start.dt.tz_convert("America/New_York").dt.date.eq(bars.session.dt.date).all():
            raise ValueError("hourly timestamps must be timezone-aware US session times")
        if ((end <= start).any() or (end.shift() > start).any()
                or (decision[bars.eligible] > start[bars.eligible]).any()):
            raise ValueError("overlapping bars or forecast made after the target opens")
    else:
        if bars.session.duplicated().any():
            raise ValueError("multiple daily bars in one session")
        decision = pd.to_datetime(bars["asof"])
        if (decision[bars.eligible].dt.date >= bars.session[bars.eligible].dt.date).any():
            raise ValueError("daily forecasts must be made before the target session")
        # Only the session and order of the two auctions are present in daily OHLC data.
        start = bars.session
        end = bars.session + pd.Timedelta(seconds=1)
    if (decision[bars.eligible].isna().any() or start.isna().any() or end.isna().any()
            or start.duplicated().any() or not start.is_monotonic_increasing):
        raise ValueError("missing or unordered event timestamps")
    bars["event_open"], bars["event_close"] = start, end
    if "dividend" in bars:
        if not np.isfinite(bars.dividend).all():
            raise ValueError("missing or nonfinite distribution")
        events = bars[bars.dividend != 0].groupby("session").dividend
        if (events.nunique() > 1).any():
            raise ValueError("conflicting ex-date distributions")
        bars["distribution"] = bars.session.map(events.first()).fillna(0).where(~bars.session.duplicated(), 0)
    else:
        bars["distribution"] = 0.0
    return bars


def entry_mask(bars, policy):
    if policy == "buy_hold":
        return np.arange(len(bars)) == 0
    if policy == "always_enter":
        return bars.eligible.to_numpy()
    if policy == "forecast":
        return (bars.expected_return > ENTRY_BPS / 10000).to_numpy()
    raise ValueError(f"unknown policy {policy}")


class CandleOrders(bt.Strategy):
    params = (("entries", None), ("hold", False), ("distributions", None), ("rate", 0.0))

    def __init__(self):
        self.fills = []
        self.marks = []
        self.dividend_cash = 0.0

    def next_open(self):
        bar, phase = divmod(len(self.data) - 1, 2)
        if phase:
            return
        credit = self.position.size * self.p.distributions[bar]
        if credit:
            self.broker.add_cash(credit)
            self.dividend_cash += credit
        if self.p.entries[bar]:
            price = self.data.open[0]
            cash = self.broker.getcash()
            qty = math.floor(cash / (price * (1 + self.p.rate)))
            if qty * price + qty * price * self.p.rate > cash:
                qty -= 1
            if qty > 0:
                self.buy(size=qty)

    prenext_open = nextstart_open = next_open

    def next(self):
        bar, phase = divmod(len(self.data) - 1, 2)
        if phase:
            self.marks.append(self.broker.getvalue())
        elif self.position and (not self.p.hold or bar == len(self.p.entries) - 1):
            # Submit immediately after the opening fill. The next event is this candle's close.
            self.close()

    def notify_order(self, order):
        if order.status == order.Completed:
            self.fills.append((len(self.data) - 1, int(order.executed.size),
                               order.executed.price, order.executed.comm))
        elif order.status not in (order.Submitted, order.Accepted):
            raise RuntimeError(f"Backtrader order {order.getstatusname()}")


def audit(bars, entries, hold, rate, capital, strategy):
    """Independent scalar ledger; compare every trade and all closing equity marks."""
    cash, shares, payments = capital, 0, 0.0
    fills, marks, exposure = [], [], []
    for i, (open_, close, dividend) in enumerate(zip(bars.open, bars.close, bars.distribution)):
        payments += shares * dividend
        cash += shares * dividend
        if entries[i]:
            qty = int(cash // (open_ + open_ * rate))
            gross = qty * open_
            if gross + gross * rate > cash:
                qty -= 1
                gross = qty * open_
            if qty > 0:
                fills.append((2 * i, qty, open_, gross * rate))
                shares += qty
                cash -= gross + gross * rate
        exposure.append(shares > 0)
        if shares and (not hold or i == len(bars) - 1):
            gross = shares * close
            fills.append((2 * i + 1, -shares, close, gross * rate))
            cash += gross - gross * rate
            shares = 0
        marks.append(cash + shares * close)
    np.testing.assert_allclose(strategy.fills, fills, rtol=1e-11, atol=1e-7)
    np.testing.assert_allclose(strategy.marks, marks, rtol=1e-11, atol=1e-6)
    np.testing.assert_allclose(strategy.dividend_cash, payments, rtol=1e-11, atol=1e-7)
    return exposure


def run(bars, policy, cost_bps, capital=INITIAL_CASH):
    rate = cost_bps / 20000
    prices = bars[["open", "close"]].to_numpy().ravel()
    times = pd.DatetimeIndex(np.column_stack((bars.event_open, bars.event_close)).ravel())
    ticks = pd.DataFrame({"price": prices}, index=times)
    feed = bt.feeds.PandasData(dataname=ticks, open="price", high="price", low="price",
                               close="price", volume=None, openinterest=None)
    entries = entry_mask(bars, policy)
    hold = policy == "buy_hold"
    sim = bt.Cerebro(cheat_on_open=True, stdstats=False)
    sim.adddata(feed)
    sim.broker.setcash(capital)
    sim.broker.setcommission(commission=rate)
    sim.addstrategy(CandleOrders, entries=entries, hold=hold, rate=rate,
                    distributions=bars.distribution.to_numpy())
    strategy, = sim.run()
    exposure = audit(bars, entries, hold, rate, capital, strategy)
    equity = pd.Series(strategy.marks, index=bars.session).groupby(level=0).last()
    daily_returns = np.diff(np.r_[capital, equity]) / np.r_[capital, equity.to_numpy()[:-1]]
    wealth = np.r_[capital, equity]
    volatility = np.std(daily_returns, ddof=1) if len(equity) > 1 else 0
    stats = dict(policy=policy, cost_bps=cost_bps, entry_threshold_bps=ENTRY_BPS if policy == "forecast" else None,
                 bars=len(bars), eligible=int(bars.eligible.sum()), sessions=len(equity),
                 entries=sum(size > 0 for _, size, _, _ in strategy.fills),
                 fills=len(strategy.fills), bar_exposure=np.mean(exposure),
                 dividends=strategy.dividend_cash, distributions_available="dividend" in bars,
                 fees=sum(commission for *_, commission in strategy.fills),
                 final_equity=equity.iloc[-1], net_return=equity.iloc[-1] / capital - 1,
                 sharpe=np.sqrt(252) * np.mean(daily_returns) / volatility if volatility else np.nan,
                 max_drawdown=(1 - wealth / np.maximum.accumulate(wealth)).max())
    fills = pd.DataFrame(strategy.fills, columns=["event", "shares", "price", "fee"])
    if not fills.empty:
        fills["session"] = bars.session.to_numpy()[fills.event // 2]
        fills["phase"] = np.where(fills.event % 2, "close", "open")
        if "target_open_time" in bars:
            fills["time"] = times.take(fills.event)
    return stats, fills, equity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--year", type=int, help="replay one calendar year from fresh capital")
    parser.add_argument("--passive-daily", type=Path,
                        help="daily QQQ panel for continuous ownership across the full session calendar")
    args = parser.parse_args()
    bars = pd.read_parquet(args.input)
    if args.year is not None:
        bars = bars.loc[pd.to_datetime(bars.session).dt.year == args.year]
    bars = prepare(bars)
    passive_bars = bars
    if args.passive_daily:
        daily = pd.read_parquet(args.passive_daily)
        window = daily.session.between(bars.session.min(), bars.session.max())
        # Buy-and-hold makes no forecast. Use the independent daily open/close and cash distributions.
        passive_bars = prepare(daily.loc[window].assign(expected_return=0.0))
        if set(passive_bars.session) != set(bars.session):
            raise ValueError("passive and active session calendars differ")
    stats, fills, equity = [], [], []
    for cost_bps in (0, 5, 10):
        for policy in POLICIES:
            summary, ledger, marks = run(passive_bars if policy == "buy_hold" else bars, policy, cost_bps)
            stats.append(summary)
            fills.append(ledger.assign(policy=policy, cost_bps=cost_bps))
            equity.append(marks.rename("equity").reset_index().assign(policy=policy, cost_bps=cost_bps))
    args.output.mkdir(parents=True, exist_ok=True)
    traded = [frame for frame in fills if not frame.empty]
    for name, frame in (("summary", pd.DataFrame(stats)), ("fills", pd.concat(traded or fills)),
                        ("daily_equity", pd.concat(equity))):
        frame.to_csv(args.output / f"{name}.csv", index=False, float_format="%.10f")


if __name__ == "__main__":
    main()
