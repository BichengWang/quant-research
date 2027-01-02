"""Do ratings and targets carry information beyond the market's move and beyond chance?

Forecasts overlap in time and repeat tickers, so no error below treats them as independent. Each estimate's error is
clustered by ticker and by analysis month (Cameron, Gelbach and Miller, 2011) and read against a t distribution with
the smaller number of clusters, less one.
"""

import math
from collections import defaultdict
from dataclasses import dataclass
from functools import cache
from statistics import fmean

MIN_CLUSTERS = 5
MIN_SAMPLE = 20  # fewer forecasts than this get no range
MIN_CROSS_SECTION = 5  # tickers a date needs to be ranked
CHECKPOINTS = (5, 10, 21, 42, 63)


@dataclass(frozen=True, slots=True)
class Estimate:
    value: float
    count: int
    low: float | None = None  # 95% range; None with too little data
    high: float | None = None
    p: float | None = None  # two-sided, against zero


@dataclass(frozen=True, slots=True)
class AgainstChance:
    actual: float
    chance: float
    excess: Estimate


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
    return Estimate(value, len(rows), value - margin, value + margin, p_value(value / error, clusters - 1))


def _without_range(result):
    return Estimate(result.value, result.count)


def mean_of(rows, read):
    if not rows:
        return None
    values = [read(row) for row in rows]
    average = fmean(values)
    return estimate(average, [(v - average) / len(values) for v in values], rows)


def _rated(rows):
    return [row for row in rows if row.side and row.daily]


def rating_return(rows):
    """Mean market-adjusted return of holding what was rated Buy and shorting what was rated Sell."""
    return mean_of(_rated(rows), lambda row: row.side * row.adjusted)


def adjusted_return(rows):
    return mean_of([row for row in rows if row.daily], lambda row: row.adjusted)


def rating_spread(rows):
    """Buys minus sells. A model that always says Sell earns nothing here in a falling market."""
    calls = _rated(rows)
    buys, sells = ([row.adjusted for row in calls if row.side == side] for side in (1, -1))
    if not buys or not sells:
        return None
    long, short = fmean(buys), fmean(sells)
    result = estimate(long - short, [(row.adjusted - long) / len(buys) if row.side > 0 else (short - row.adjusted) / len(sells)
                                     for row in calls], calls)
    return _without_range(result) if min(len(buys), len(sells)) < MIN_SAMPLE else result


def hit_rate(rows):
    """Share of ratings on the right side of the market, against the share the same mix of buys and sells would get
    by chance (Pesaran and Timmermann, 1992)."""
    calls = _rated(rows)
    if not calls:
        return None
    buy, beat = [row.side > 0 for row in calls], [row.adjusted > 0 for row in calls]
    hit = [a == b for a, b in zip(buy, beat)]
    actual, buys, beats = fmean(hit), fmean(buy), fmean(beat)
    chance = buys * beats + (1 - buys) * (1 - beats)
    return AgainstChance(actual, chance, estimate(actual - chance, [
        (h - actual - (2 * beats - 1) * (b - buys) - (2 * buys - 1) * (m - beats)) / len(calls)
        for h, b, m in zip(hit, buy, beat)], calls))


def target_hits(rows):
    """Share of targets reached, against a trendless price with the stock's past volatility.

    Targets above and below the start weigh the same: a falling market reaches most low targets and few high ones
    whatever the forecaster knew, and equal weights cancel that.
    """
    targets = [row for row in rows if row.reached is not None and row.reach_chance is not None]
    sides = [[row for row in targets if (row.target > row.start) == up] for up in (True, False)]
    if not all(sides):
        return None

    def even(read):
        return [fmean(read(row) for row in side) for side in sides]

    gaps = even(lambda row: row.reached - row.reach_chance)
    result = estimate(fmean(gaps), [(row.reached - row.reach_chance - gaps[row.target < row.start])
                                    / len(sides[row.target < row.start]) / 2 for row in targets], targets)
    return AgainstChance(fmean(even(lambda row: row.reached)), fmean(even(lambda row: row.reach_chance)),
                         _without_range(result) if min(map(len, sides)) < MIN_SAMPLE else result)


def target_accuracy(rows):
    """1 - squared target error / squared change, each per unit of risk. Below zero, no change was the better forecast."""
    targets = [row for row in rows if row.target and row.risk]
    base = [(math.log(row.end / row.start) / row.risk) ** 2 for row in targets]
    miss = [(math.log(row.end / row.target) / row.risk) ** 2 for row in targets]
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
        if row.target and row.risk and row.daily:
            dates[row.forecast.day].append(row)
    for group in dates.values():
        if len({row.forecast.ticker for row in group}) >= MIN_CROSS_SECTION:
            used += group
            x += _centered_ranks([math.log(row.target / row.start) / row.risk for row in group])
            y += _centered_ranks([row.adjusted / row.risk for row in group])
    xx, yy = sum(a * a for a in x), sum(b * b for b in y)
    if not xx or not yy:
        return None
    value = sum(a * b for a, b in zip(x, y)) / math.sqrt(xx * yy)
    return estimate(value, [a * b / math.sqrt(xx * yy) - value / 2 * (a * a / xx + b * b / yy) for a, b in zip(x, y)], used)


def by_session(rows):
    """Mean rated return after each number of sessions, for forecasts that ran at least that long."""
    calls = _rated(rows)
    return [(n, mean_of([row for row in calls if len(row.daily) >= n], lambda row, n=n: row.side * sum(row.daily[:n])))
            for n in CHECKPOINTS]


def readings(results):
    """better, worse, unclear or few for a family of estimates, with Holm's correction.

    Among twenty models with no skill, one would pass an uncorrected 5% test by luck.
    """
    words = ["few" if r is None or r.p is None else "unclear" for r in results]
    order = sorted((r.p, k) for k, r in enumerate(results) if r is not None and r.p is not None)
    for rank, (p, k) in enumerate(order):
        if p >= 0.05 / (len(order) - rank):
            break
        words[k] = "better" if results[k].value > 0 else "worse"
    return words
