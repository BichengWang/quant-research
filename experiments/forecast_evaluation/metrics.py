"""Step 4, statistics: amounts and their uncertainty, for the account and for the forecasts behind it.

Forecasts overlap in time and repeat tickers, so no error below treats them as independent. Each estimate's error is
clustered by ticker and by analysis month (Cameron, Gelbach and Miller, 2011) and read against a t distribution with
the smaller number of clusters, less one.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from statistics import fmean

import numpy as np
import pandas as pd

from backtest.metrics import YEAR
from backtest.validation import (
    min_track_record,
    moments,
    probabilistic_sharpe,
    sharpe_interval,
)
from experiments.forecast_evaluation.strategy import COSTS

MIN_CLUSTERS = 5
MIN_SAMPLE = 20  # fewer forecasts than this get no range
MIN_CROSS_SECTION = 5  # tickers a date needs to be ranked
CHECKPOINTS = (5, 10, 21, 42, 63)
BUCKETS = ((-math.inf, -0.10), (-0.10, -0.05), (-0.05, 0.0), (0.0, 0.05), (0.05, 0.10), (0.10, math.inf))  # expected return
# Each ticker is in one group, so the groups add up to the whole strategy. Tickers not listed are "Other".
GROUPS = {name: tuple(tickers.split()) for name, tickers in {
    "Index": "SPY QQQ SOXX XBI",
    "AI": "NVDA AMD ANET ARM MU INTC AVGO SMCI SNDK MRVL QCOM BE GEV CRDO NBIS LITE COHR AMAT ORCL DELL",
    "Big": "CRM MSFT META AAPL GOOGL AMZN TSLA NFLX",
    "Alpha": "STRL MKSI KGC LLY UBER TEAM NOW INTU",
    "Candidates": "TCEHY PDD BABA JD MCD NKE ADBE TLT UNH NVO U RBLX PYPL LEN LULU TMUS PFE SPGI ZM KKR",
}.items()}
OTHER = "Other"
GROUP_OF = {ticker: name for name, tickers in GROUPS.items() for ticker in tickers}
MIN_SESSIONS = 20  # fewer daily returns than this get no interval or t-statistic


# ---------------------------------------------------------------- the account

def newey_west_alpha(returns, market):
    """(t-statistic of daily alpha, market beta) with Newey and West (1987) errors."""
    y, x = np.asarray(returns, float), np.column_stack([np.ones(len(market)), np.asarray(market, float)])
    inverse = np.linalg.inv(x.T @ x)
    beta = inverse @ x.T @ y
    scores = x * (y - x @ beta)[:, None]
    lags = int(4 * (len(y) / 100) ** (2 / 9))
    middle = scores.T @ scores
    for lag in range(1, lags + 1):
        cross = scores[lag:].T @ scores[:-lag]
        middle += (1 - lag / (lags + 1)) * (cross + cross.T)
    error = math.sqrt((inverse @ middle @ inverse)[0, 0])
    return beta[0] / error if error else None, beta[1]


def line(returns):
    """Statistics any investment has, from its daily returns."""
    r = np.asarray(returns, float)
    growth = np.cumprod(1 + r)
    peak = np.maximum.accumulate(np.maximum(growth, 1))
    drawdown = float(np.max(1 - growth / peak))
    downside = math.sqrt(np.mean(np.minimum(r, 0) ** 2))
    deviation = r.std(ddof=1) if len(r) > 1 else 0.0
    yearly = growth[-1] ** (YEAR / len(r)) - 1
    worst = np.sort(r)[: max(1, int(0.05 * len(r)))]
    return {"total": growth[-1] - 1, "yearly": yearly, "volatility": deviation * math.sqrt(YEAR),
            "sharpe": r.mean() / deviation * math.sqrt(YEAR) if deviation else None,
            "sortino": r.mean() / downside * math.sqrt(YEAR) if downside else None, "drawdown": drawdown,
            "calmar": yearly / drawdown if drawdown else None, "worst_days": worst.mean()}


def account(replay):
    """The strategy's own statistics: risk, market exposure, trading and how sure its Sharpe is."""
    result = replay.result
    r, market = result.returns.to_numpy(), result.benchmark.to_numpy()
    weights = result.weights
    out = {**line(r), "sessions": len(r), "gross": weights.abs().sum(axis=1).mean(), "net": weights.sum(axis=1).mean(),
           "positions": (weights != 0).sum(axis=1).mean(), "turnover": result.turnover.mean() * YEAR,
           "cost": result.turnover.sum() * COSTS.slippage_bps / 1e4}
    if len(r) >= MIN_SESSIONS and r.std():
        with np.errstate(invalid="ignore"):  # a book that is mostly cash can draw a sample without returns: no interval
            interval = sharpe_interval(r)
        _, skew, kurtosis = moments(r)
        alpha_t, beta = newey_west_alpha(r, market)
        needed = min_track_record(r)
        out |= {"sharpe_low": interval["low"], "sharpe_high": interval["high"], "probability": probabilistic_sharpe(r),
                "needed": None if math.isinf(needed) else needed, "skew": skew, "kurtosis": kurtosis - 3, "beta": beta,
                "alpha": (r.mean() - beta * market.mean()) * YEAR, "alpha_t": alpha_t,
                "correlation": float(np.corrcoef(r, market)[0, 1])}
    return out


def by_month(replay):
    """Return, risk and money at work in each calendar month."""
    result = replay.result
    weights = result.weights.loc[result.returns.index]
    days = pd.DataFrame({"returns": result.returns, "gross": weights.abs().sum(axis=1), "net": weights.sum(axis=1),
                         "positions": (weights != 0).sum(axis=1)})
    return [{"month": str(month), "return": (1 + part.returns).prod() - 1, "volatility": part.returns.std() * math.sqrt(YEAR) if len(part) > 1 else None,
             "gross": part.gross.mean(), "net": part.net.mean(), "positions": part.positions.mean()}
            for month, part in days.groupby(result.returns.index.to_period("M"))]


def trade_statistics(trades):
    """Closed and open positions by side: profit as a share of equity, and return on the money in the position."""
    rows = []
    for name, part in (("All", trades), ("Long", trades[trades.side > 0]), ("Short", trades[trades.side < 0])):
        if len(part):
            gains, losses = part.profit[part.profit > 0], part.profit[part.profit < 0]
            rows.append({"name": name, "trades": len(part), "profit": part.profit.sum(), "mean_return": part["return"].mean(),
                         "median_return": part["return"].median(), "mean_profit": part.profit.mean(),
                         "payoff": gains.mean() / -losses.mean() if len(gains) and len(losses) else None,
                         "profit_factor": gains.sum() / -losses.sum() if len(losses) else None,
                         "sessions": part.sessions.mean()})
    return rows


def group_profit(replay):
    """What each ticker group added to the account. Sharpe and alpha are those of its daily profit."""
    rows, trades = [], replay.trades
    market = replay.result.benchmark.to_numpy()
    trade_group = trades.ticker.map(lambda ticker: GROUP_OF.get(ticker, OTHER))
    for name in (*GROUPS, OTHER):
        part = trades[trade_group == name]
        if not len(part):
            continue
        daily = replay.profit[part.ticker.unique()].loc[replay.result.returns.index].sum(axis=1).to_numpy()
        measured = len(daily) >= MIN_SESSIONS and daily.std() > 0
        rows.append({"group": name, "tickers": part.ticker.nunique(), "trades": len(part), "profit": part.profit.sum(),
                     "long": part.profit[part.side > 0].sum(), "short": part.profit[part.side < 0].sum(),
                     "mean_return": part["return"].mean(),
                     "sharpe": daily.mean() / daily.std(ddof=1) * math.sqrt(YEAR) if measured else None,
                     "alpha_t": newey_west_alpha(daily, market)[0] if measured else None})
    return rows


# ---------------------------------------------------------------- the forecasts

@dataclass(frozen=True, slots=True)
class Estimate:
    value: float
    count: int
    low: float | None = None  # 95% range; None with too little data
    high: float | None = None
    t: float | None = None
    p: float | None = None  # two-sided, against zero


def p_value(t, df):
    """Two-sided p-value of Student's t. With x = sqrt(df) tan(a) its density is cos(a)^(df - 1), integrated by Simpson."""
    def area(low, high, steps=400):
        width = (high - low) / steps
        return width / 3 * sum((1 if k in (0, steps) else 4 if k % 2 else 2) * max(0.0, math.cos(low + k * width)) ** (df - 1)
                               for k in range(steps + 1))
    return area(math.atan(abs(t) / math.sqrt(df)), math.pi / 2) / area(0, math.pi / 2)


@cache
def critical(df):
    low, high = 0.0, 1000.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if p_value(middle, df) > 0.05 else (low, middle)
    return (low + high) / 2


def estimate(value, influence, rows):
    """An estimate from each row's influence on it, with errors clustered by ticker and month."""
    plain = Estimate(value, len(rows))
    if len(rows) < MIN_SAMPLE:
        return plain
    sums = [defaultdict(float) for _ in range(3)]
    for row, part in zip(rows, influence, strict=True):
        ticker, month = row.forecast.ticker, row.month
        for groups, key in zip(sums, (ticker, month, (ticker, month))):
            groups[key] += part
    clusters = min(len(sums[0]), len(sums[1]))
    if clusters < MIN_CLUSTERS:
        return plain
    ticker, month, both = (len(g) / (len(g) - 1) * sum(x * x for x in g.values()) for g in sums)
    # The two-way sum can fall below either one-way variance in small samples; keep the largest.
    error = math.sqrt(max(ticker + month - both, ticker, month))
    if not error:
        return plain
    margin = critical(clusters - 1) * error
    return Estimate(value, len(rows), value - margin, value + margin, value / error, p_value(value / error, clusters - 1))


def _without_range(result):
    return Estimate(result.value, result.count)


def mean_of(rows, read):
    if not rows:
        return None
    values = [read(row) for row in rows]
    average = fmean(values)
    return estimate(average, [(v - average) / len(values) for v in values], rows)


def _measured(rows):
    return [row for row in rows if row.daily]


def adjusted_return(rows):
    """Mean return beyond beta times the market's."""
    return mean_of(_measured(rows), lambda row: row.adjusted)


def directed_return(rows):
    """Mean market-adjusted return in the direction of the rating, one unit per buy or sell forecast."""
    return mean_of([row for row in _measured(rows) if row.side], lambda row: row.side * row.adjusted)


def spread(rows):
    """Buys' mean market-adjusted return less sells'."""
    calls = [row for row in _measured(rows) if row.side]
    buys, sells = ([row.adjusted for row in calls if row.side == side] for side in (1, -1))
    if not buys or not sells:
        return None
    long, short = fmean(buys), fmean(sells)
    result = estimate(long - short, [(row.adjusted - long) / len(buys) if row.side > 0 else (short - row.adjusted) / len(sells)
                                     for row in calls], calls)
    return Estimate(result.value, result.count) if min(len(buys), len(sells)) < MIN_SAMPLE else result


def slope(rows):
    """Realized return per unit of expected return: 1 for forecasts of the right size, 0 for uninformative ones."""
    used = [row for row in rows if row.expected is not None]
    x, y = np.array([row.expected for row in used]), np.array([row.realized for row in used])
    if len(used) < 3 or not x.std():
        return None
    centered = x - x.mean()
    value = centered @ y / (centered @ centered)
    residual = y - y.mean() - value * centered
    return estimate(float(value), list(centered * residual / (centered @ centered)), used)


def error_reduction(rows):
    """1 - squared target error / squared change, each per unit of risk. Below zero, no change was the better forecast."""
    targets = [row for row in rows if row.expected is not None and row.risk]
    base = [(row.realized / row.risk) ** 2 for row in targets]
    miss = [((row.realized - row.expected) / row.risk) ** 2 for row in targets]
    if not sum(base):
        return None
    skill = 1 - sum(miss) / sum(base)
    return estimate(skill, [((1 - skill) * b - m) / sum(base) for b, m in zip(base, miss)], targets)


def _centered_ranks(values):
    """Ranks from -1/2 to 1/2 with ties averaged."""
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks, first = [0.0] * len(values), 0
    while first < len(order):
        last = first
        while last + 1 < len(order) and values[order[last + 1]] == values[order[first]]:
            last += 1
        for k in range(first, last + 1):
            ranks[order[k]] = (first + last) / 2 / (len(order) - 1) - 0.5
        first = last + 1
    return ranks


def rank_correlation(rows):
    """Rank information coefficient within each analysis date, which removes the market's own move."""
    dates, used, x, y = defaultdict(list), [], [], []
    for row in rows:
        if row.expected is not None and row.risk and row.daily:
            dates[row.forecast.day].append(row)
    for group in dates.values():
        if len({row.forecast.ticker for row in group}) >= MIN_CROSS_SECTION:
            used += group
            x += _centered_ranks([row.expected / row.risk for row in group])
            y += _centered_ranks([row.adjusted / row.risk for row in group])
    xx, yy = sum(a * a for a in x), sum(b * b for b in y)
    if not xx or not yy:
        return None
    value = sum(a * b for a, b in zip(x, y)) / math.sqrt(xx * yy)
    return estimate(value, [a * b / math.sqrt(xx * yy) - value / 2 * (a * a / xx + b * b / yy) for a, b in zip(x, y)], used)


def by_session(rows):
    """Mean market-adjusted return in the rating's direction after each number of sessions."""
    calls = [row for row in _measured(rows) if row.side]
    return [(n, mean_of([row for row in calls if len(row.daily) >= n], lambda row, n=n: row.side * sum(row.daily[:n])))
            for n in CHECKPOINTS]


def by_expected(rows):
    """Mean expected, realized and market-adjusted return for each band of expected return."""
    bands = []
    for low, high in BUCKETS:
        part = [row for row in rows if row.expected is not None and low <= row.expected < high]
        if part:
            bands.append({"low": None if math.isinf(low) else low, "high": None if math.isinf(high) else high, "count": len(part),
                          "expected": fmean(row.expected for row in part), "realized": fmean(row.realized for row in part),
                          "adjusted": adjusted_return(part)})
    return bands


def group_forecasts(rows):
    """Expected and realized returns of each ticker group's ended forecasts."""
    groups = defaultdict(list)
    for row in rows:
        if row.expected is not None:
            groups[GROUP_OF.get(row.forecast.ticker, OTHER)].append(row)
    return [{"group": name, "tickers": len({row.forecast.ticker for row in part}), "count": len(part),
             "expected": fmean(row.expected for row in part), "realized": fmean(row.realized for row in part),
             "directed_return": directed_return(part), "error_reduction": error_reduction(part)}
            for name in (*GROUPS, OTHER) if (part := groups.get(name))]


def forecast_statistics(rows):
    return {"directed_return": directed_return(rows), "spread": spread(rows), "rank_correlation": rank_correlation(rows),
            "slope": slope(rows), "error_reduction": error_reduction(rows)}
