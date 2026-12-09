"""TD9 across tickers: search a fixed rule grid on 1995–2014, then test the frozen winners on 2015–2026.

The protocol is docs/td9-scan-protocol.md. Two universes: 26 ETFs from Yahoo, and S&P 500 stocks with
their historical membership from the frozen archive. Every rule is long only and runs as one pooled,
shared-capital book per universe. The development stage cuts all prices at the end of 2014 before
computing anything and writes `frozen.json`; the holdout stage replays only the frozen rules.

    python -m experiments.td9_scan.study development --archive <dir> --fetch
    python -m experiments.td9_scan.study holdout --archive <dir>
    python -m experiments.td9_scan.study survivorship --archive <dir>   # descriptive, added after the holdout
    python -m experiments.td9_scan.study early --archive <dir> --fetch  # pre-1995 follow-up on the weekly buy setup
"""

import argparse
import json
from dataclasses import asdict, dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew, spearmanr

from experiments.market_state.daily import file_digest
from experiments.sharpe_scan.study import deflated_sharpe, fetch, raw_path, sharpe, t_bill
from experiments.weekly_indicators.study import ARCHIVE_HASHES

ETFS = ('SPY', 'QQQ', 'IWM', 'DIA', 'MDY',
        'XLB', 'XLE', 'XLF', 'XLI', 'XLK', 'XLP', 'XLU', 'XLV', 'XLY',
        'EFA', 'EEM', 'EWJ', 'VNQ',
        'TLT', 'IEF', 'LQD', 'HYG',
        'GLD', 'SLV', 'DBC', 'USO')
INPUTS = ETFS + ('^IRX',)
FETCH_START, FETCH_END = date(1993, 1, 1), date(2026, 12, 4)
LOAD_START = pd.Timestamp('1993-01-01')
FIRST = pd.Timestamp('1995-01-03')
HALF = pd.Timestamp('2005-01-01')
DEV_END = pd.Timestamp('2014-12-31')
HOLDOUT = pd.Timestamp('2015-01-02')
DAYS = 252
TREND = {'daily': 200, 'weekly': 40}
HOLDS = {'daily': (3, 5, 9, 13, 21), 'weekly': (2, 4, 9, 13)}
NEIGHBOURS = ((3, 8), (3, 10), (5, 8), (5, 10))
SETTINGS = {'etf': {'slots': 5, 'cost': 2e-4}, 'stock': {'slots': 20, 'cost': 5e-4}, 'index': {'slots': 1, 'cost': 2e-4}}
EARLY_START, EARLY_INDEX_END, EARLY_STOCK_END = date(1927, 12, 1), date(1992, 12, 31), date(1994, 12, 31)
EARLY_STOCK_START, OVERLAY_START = pd.Timestamp('1968-01-01'), pd.Timestamp('1960-01-01')
EARLY_RULE = ('weekly', 'buy', 'any', 'any', 9)
MIN_EVENTS = 5
TOP = 3
GATES = ('gate_interval', 'gate_halves', 'gate_breadth', 'gate_sharpe', 'gate_neighbours')
BORROW_SPREAD = 0.01
MAX_LEVERAGE = 3.0


# ---------------------------------------------------------------- rules

@dataclass(frozen=True)
class Rule:
    universe: str          # 'etf' or 'stock'
    bars: str              # 'daily' or 'weekly'
    side: str              # 'buy' (9 lower closes) or 'sell' (9 higher closes); the position is always long
    trend: str             # 'any', 'up' (close above its average) or 'down'
    perfection: str        # 'any' or 'perfected'
    hold: int              # bars held after the entry
    lag: int = 4
    count: int = 9

    @property
    def key(self):
        setup = '' if (self.lag, self.count) == (4, 9) else f'/l{self.lag}c{self.count}'
        return f'{self.universe}/{self.bars}/{self.side}/{self.trend}/{self.perfection}/h{self.hold}{setup}'

    @property
    def label(self):
        trend = {'any': '', 'up': ', uptrend', 'down': ', downtrend'}[self.trend]
        perfect = ', perfected' if self.perfection == 'perfected' else ''
        unit = 'days' if self.bars == 'daily' else 'weeks'
        return f'{self.bars.capitalize()} {self.side} setup{trend}{perfect}, hold {self.hold} {unit}'


def grid(universe):
    perfections = ('any', 'perfected') if universe == 'etf' else ('any',)
    return [Rule(universe, bars, side, trend, perfection, hold)
            for bars in ('daily', 'weekly') for side in ('buy', 'sell') for trend in ('any', 'up', 'down')
            for perfection in perfections for hold in HOLDS[bars]]


def references(universe):
    return [Rule(universe, bars, 'buy', 'any', 'any', 9) for bars in ('daily', 'weekly')]


# ---------------------------------------------------------------- inputs

@dataclass
class Universe:
    """Adjusted prices on one session calendar; NaN where a security has no observed close."""
    name: str
    close: pd.DataFrame
    rf: pd.Series
    high: pd.DataFrame | None = None
    low: pd.DataFrame | None = None
    open: pd.DataFrame | None = None
    member: pd.DataFrame | None = None   # index membership on each session; None for ETFs

    def cut(self, end):
        keep = self.close.index <= end
        frame = lambda x: None if x is None else x.loc[keep]
        return replace(self, close=self.close.loc[keep], rf=self.rf.loc[keep], high=frame(self.high),
                       low=frame(self.low), open=frame(self.open), member=frame(self.member))


def load_etfs(raw, until=None):
    bars = {}
    for symbol in INPUTS:
        path = raw_path(raw, symbol)
        if not path.exists():
            raise FileNotFoundError(f'{path}: run with --fetch to freeze the Yahoo inputs')
        frame = pd.read_csv(path, parse_dates=['date'], index_col='date')
        bars[symbol] = frame.loc[(frame.index >= LOAD_START) & (frame.index <= (until or frame.index[-1]))]
    calendar = bars['SPY'].index
    factor = {s: bars[s].adj_close / bars[s].close for s in ETFS}
    side = lambda column: pd.DataFrame({s: (bars[s][column] * factor[s]) for s in ETFS}).reindex(calendar)
    close = pd.DataFrame({s: bars[s].adj_close for s in ETFS}).reindex(calendar)
    return Universe('etf', close, t_bill(bars['^IRX'].close, calendar), high=side('high'), low=side('low'),
                    open=side('open')), bars


def check_archive(archive):
    observed = {name: file_digest(archive / name) for name in ARCHIVE_HASHES}
    if observed != ARCHIVE_HASHES:
        raise ValueError('S&P 500 archive SHA-256 differs from the frozen files')


def load_stocks(archive, rf_source, until=None, start=LOAD_START, calendar=None):
    """Adjusted closes of every stock that was an index member since `start`, and daily membership.

    The session calendar is the archive's SPY sessions unless `calendar` is given (SPY lists in 1993).
    Sessions before the first historical roster have no members.
    """
    end = until or pd.Timestamp.max
    members = pd.read_parquet(archive / 'members.parquet')
    members = members.loc[members.date <= end]
    names = set(members.loc[members.date >= start, 'ticker']) | set(
        members.loc[members.date == members.loc[members.date < start, 'date'].max(), 'ticker'])
    prices = pd.read_parquet(archive / 'prices.parquet', columns=['date', 'ticker', 'adj_close', 'volume'],
                             filters=[('date', '>=', start), ('date', '<=', end)])
    no_trade = pd.read_csv(archive / 'no_trade_days.csv', parse_dates=['date'])
    prices = prices.loc[prices.ticker.isin(names | {'SPY'})]
    observed = (prices.adj_close.gt(0) & np.isfinite(prices.adj_close)
                & (prices.volume.isna() | prices.volume.gt(0)))
    blocked = pd.MultiIndex.from_frame(no_trade[['ticker', 'date']])
    observed &= ~pd.MultiIndex.from_frame(prices[['ticker', 'date']]).isin(blocked)
    close = prices.loc[observed].pivot(index='date', columns='ticker', values='adj_close')
    if calendar is None:
        calendar = pd.DatetimeIndex(close['SPY'].dropna().index)
    close = close.reindex(calendar).drop(columns='SPY', errors='ignore')
    rosters = members.groupby('date').ticker.agg(frozenset)
    tickers = list(close.columns)
    table = np.array([[t in roster for t in tickers] for roster in rosters] + [[False] * len(tickers)], dtype=bool)
    row = rosters.index.searchsorted(calendar, side='right') - 1   # -1 picks the empty last row
    member = pd.DataFrame(table[row], index=calendar, columns=tickers)
    rf = rf_source.reindex(calendar.union(rf_source.index)).ffill().reindex(calendar).fillna(0)
    return Universe('stock', close, rf, member=member)


# ---------------------------------------------------------------- signals

def streak(mask):
    """Length of the run of True values ending at each position."""
    total = np.cumsum(mask)
    return total - np.maximum.accumulate(np.where(mask, 0, total))


def setups(close, lag, count):
    """Buy and sell setup completions: `count` closes in a row below (above) the close `lag` bars back."""
    earlier = np.full_like(close, np.nan)
    earlier[lag:] = close[:-lag]
    return streak(close < earlier) == count, streak(close > earlier) == count


def perfected(buy, high, low):
    """Bars 8 or 9 reach beyond bars 6 and 7: the lower low (buy) or the higher high (sell)."""
    def at(x, back):
        out = np.full_like(x, np.nan)
        out[back:] = x[:len(x) - back]
        return out
    if buy:
        return np.fmin(low, at(low, 1)) <= np.fmin(at(low, 2), at(low, 3))
    return np.fmax(high, at(high, 1)) >= np.fmax(at(high, 2), at(high, 3))


class Panel:
    """A universe's derived arrays: returns, eligibility, benchmark and cached setup events."""

    def __init__(self, universe):
        self.u = universe
        self.name = universe.name
        self.calendar = universe.close.index
        self.n, self.m = universe.close.shape
        self.slots = SETTINGS[self.name]['slots']
        self.cost = SETTINGS[self.name]['cost']
        self.rf = universe.rf.to_numpy()
        listed = universe.close.ffill().shift(1).notna().to_numpy()
        self.eligible = listed if universe.member is None else listed & universe.member.shift(1, fill_value=False).to_numpy()
        self.excess = self.excess_of(universe.close)
        self.bench = self.benchmark(self.excess)
        monday = self.calendar - pd.to_timedelta(self.calendar.weekday, unit='D')
        self.week = np.unique(monday.to_numpy(), return_inverse=True)[1]
        self.week_first = np.flatnonzero(np.r_[True, self.week[1:] != self.week[:-1]])
        self._events = {}

    def excess_of(self, prices):
        returns = prices.ffill().pct_change(fill_method=None).to_numpy()
        return np.where(np.isnan(returns), 0.0, returns - self.rf[:, None])

    def benchmark(self, excess):
        count = self.eligible.sum(1)
        return np.where(count > 0, (excess * self.eligible).sum(1) / np.maximum(count, 1), 0.0)

    def events(self, bars, lag, count):
        """Every setup as (column, calendar position of its bar's last session, side, uptrend, perfected)."""
        key = (bars, lag, count)
        if key in self._events:
            return self._events[key]
        u = self.u
        window = TREND[bars]
        member = None if u.member is None else u.member.to_numpy()
        out = []
        for col in range(self.m):
            close = u.close.iloc[:, col].to_numpy()
            pos = np.flatnonzero(~np.isnan(close))
            if len(pos) == 0:
                continue
            c = close[pos]
            hi = None if u.high is None else u.high.iloc[:, col].to_numpy()[pos]
            lo = None if u.low is None else u.low.iloc[:, col].to_numpy()[pos]
            if bars == 'weekly':
                wk = self.week[pos]
                first = np.flatnonzero(np.r_[True, wk[1:] != wk[:-1]])
                last = np.r_[first[1:] - 1, len(pos) - 1]
                c = c[last]
                if hi is not None:
                    hi, lo = np.maximum.reduceat(hi, first), np.minimum.reduceat(lo, first)
                pos = pos[last]
            if len(c) < window:
                continue
            average = np.convolve(c, np.ones(window) / window)[window - 1:len(c)]
            valid = np.r_[np.zeros(window - 1, bool), np.ones(len(c) - window + 1, bool)]
            up = np.r_[np.zeros(window - 1, bool), c[window - 1:] > average]
            buy, sell = setups(c, lag, count)
            for side, fired in (('buy', buy), ('sell', sell)):
                idx = np.flatnonzero(fired & valid)
                if member is not None:
                    idx = idx[member[pos[idx], col]]
                if not len(idx):
                    continue
                perfect = (perfected(side == 'buy', hi, lo)[idx] if hi is not None
                           else np.zeros(len(idx), bool))
                out.append(pd.DataFrame({'col': col, 'pos': pos[idx], 'side': side, 'up': up[idx],
                                         'perfected': perfect}))
        frame = (pd.concat(out, ignore_index=True) if out
                 else pd.DataFrame({'col': [], 'pos': [], 'side': [], 'up': [], 'perfected': []}))
        self._events[key] = frame
        return frame

    def trades(self, rule, late=0):
        """Entry and exit session indices of every signal the rule acts on; `late` shifts both."""
        ev = self.events(rule.bars, rule.lag, rule.count)
        pick = ev.side.eq(rule.side).to_numpy()
        if rule.trend != 'any':
            pick &= ev.up.to_numpy() == (rule.trend == 'up')
        if rule.perfection == 'perfected':
            pick &= ev.perfected.to_numpy()
        col = ev.col.to_numpy()[pick].astype(int)
        entry = ev.pos.to_numpy()[pick].astype(int) + 1
        keep = entry < self.n
        col, entry = col[keep], entry[keep]
        if rule.bars == 'daily':
            exit_ = entry + rule.hold
        else:
            week = self.week[entry] + rule.hold
            exit_ = np.where(week < len(self.week_first),
                             self.week_first[np.minimum(week, len(self.week_first) - 1)], self.n - 1)
        entry, exit_ = entry + late, np.minimum(exit_ + late, self.n - 1)
        keep = entry < self.n
        return col[keep], entry[keep], exit_[keep]

    def held(self, rule, late=0):
        """True on each session whose return the rule earns: after the entry close through the exit close."""
        col, entry, exit_ = self.trades(rule, late)
        diff = np.zeros((self.n + 1, self.m), np.int32)
        np.add.at(diff, (entry + 1, col), 1)
        np.add.at(diff, (exit_ + 1, col), -1)
        return np.cumsum(diff[:self.n], axis=0) > 0, col, entry


def pooled(held, excess, slots, cost, cost_multiple=1.0):
    """Each open trade gets 1 / max(slots, open trades) of capital; the rest earns the T-bill."""
    count = held.sum(1)
    weight = held / np.maximum(slots, count)[:, None]
    gross = (weight * excess).sum(1)
    turnover = np.abs(np.diff(weight, axis=0, prepend=0)).sum(1)
    return pd.DataFrame({'net': gross - turnover * cost * cost_multiple, 'gross': gross,
                         'exposure': weight.sum(1), 'turnover': turnover})


# ---------------------------------------------------------------- statistics

def alpha_beta(s, b):
    var = np.var(b)
    beta = np.cov(s, b, bias=True)[0, 1] / var if var > 0 else 0.0
    return (np.mean(s) - beta * np.mean(b)) * DAYS, beta


def bootstrap_alpha(s, b, draws=2000, block=21, seed=41):
    """95% interval of annualized alpha from circular block-bootstrap resamples, refitting beta each draw."""
    s, b = np.asarray(s, float), np.asarray(b, float)
    n = len(s)
    starts = np.random.default_rng(seed).integers(0, n, size=(draws, -(-n // block)))
    values = []
    for chunk in np.array_split(starts, 10):
        index = (chunk[:, :, None] + np.arange(block)).reshape(len(chunk), -1)[:, :n] % n
        x, y = s[index], b[index]
        xm, ym = x.mean(1), y.mean(1)
        var = (y * y).mean(1) - ym ** 2
        beta = np.where(var > 0, ((x * y).mean(1) - xm * ym) / np.where(var > 0, var, 1), 0)
        values.append((xm - beta * ym) * DAYS)
    return tuple(np.percentile(np.concatenate(values), [2.5, 97.5]))


def drawdown(excess, rf):
    wealth = np.cumprod(1 + excess + rf)
    return float(1 - (wealth / np.maximum.accumulate(wealth)).min())


def cagr(excess, rf):
    return float(np.prod(1 + excess + rf) ** (DAYS / len(excess)) - 1)


def describe(s, b, rf, exposure=None, turnover=None, interval=True):
    alpha, beta = alpha_beta(s, b)
    row = {'sessions': len(s), 'sharpe': sharpe(s), 'bench_sharpe': sharpe(b), 'alpha': alpha, 'beta': beta,
           'excess_return': np.mean(s) * DAYS, 'volatility': np.std(s, ddof=1) * np.sqrt(DAYS),
           'cagr': cagr(s, rf), 'bench_cagr': cagr(b, rf), 'max_drawdown': drawdown(s, rf),
           'bench_max_drawdown': drawdown(b, rf)}
    if exposure is not None:
        row |= {'exposure': float(np.mean(exposure)), 'turnover': float(np.mean(turnover) * DAYS)}
    if interval:
        row['alpha_low'], row['alpha_high'] = bootstrap_alpha(s, b)
    return row


def edges(held, col, entry, panel, window):
    """Per instrument: events, and mean excess on held sessions minus mean excess on eligible sessions."""
    x, h, e = panel.excess[window], held[window], panel.eligible[window]
    with np.errstate(invalid='ignore', divide='ignore'):
        edge = (x * h).sum(0) / h.sum(0) - (x * e).sum(0) / e.sum(0)
    events = np.bincount(col[window[entry]], minlength=panel.m)
    return pd.DataFrame({'instrument': panel.u.close.columns, 'events': events, 'edge': edge * DAYS})


def windows(calendar, end):
    return {'development': (calendar >= FIRST) & (calendar <= DEV_END),
            'first_half': (calendar >= FIRST) & (calendar < HALF),
            'second_half': (calendar >= HALF) & (calendar <= DEV_END),
            'holdout': (calendar >= HOLDOUT) & (calendar <= end)}


# ---------------------------------------------------------------- development stage

def develop(panels):
    """Score the full grid on development data and freeze the stable rules. Panels must end by 2014."""
    for panel in panels.values():
        if panel.calendar[-1] > DEV_END:
            raise ValueError('the development stage must not see prices after 2014')
    rows, edge_rows, frozen = [], [], []
    for name, panel in panels.items():
        w = windows(panel.calendar, DEV_END)
        for rule in grid(name):
            held, col, entry = panel.held(rule)
            book = pooled(held, panel.excess, panel.slots, panel.cost)
            s, b, rf = book.net.to_numpy(), panel.bench, panel.rf
            d = w['development']
            row = asdict(rule) | {'key': rule.key, 'label': rule.label}
            row |= describe(s[d], b[d], rf[d], book.exposure.to_numpy()[d], book.turnover.to_numpy()[d])
            row['alpha_first_half'] = alpha_beta(s[w['first_half']], b[w['first_half']])[0]
            row['alpha_second_half'] = alpha_beta(s[w['second_half']], b[w['second_half']])[0]
            edge = edges(held, col, entry, panel, d)
            counted = edge.loc[edge.events >= MIN_EVENTS]
            row['instruments'] = len(counted)
            row['positive_share'] = counted.edge.gt(0).mean() if len(counted) else np.nan
            row['events'] = int(edge.events.sum())
            neighbour = []
            for lag, count in NEIGHBOURS:
                other = replace(rule, lag=lag, count=count)
                nb = pooled(panel.held(other)[0], panel.excess, panel.slots, panel.cost).net.to_numpy()
                neighbour.append(alpha_beta(nb[d], b[d])[0])
            row |= {f'alpha_l{lag}c{count}': a for (lag, count), a in zip(NEIGHBOURS, neighbour)}
            gates = {'gate_interval': row['alpha_low'] > 0,
                     'gate_halves': row['alpha_first_half'] > 0 and row['alpha_second_half'] > 0,
                     'gate_breadth': row['positive_share'] >= 0.6,
                     'gate_sharpe': row['sharpe'] > row['bench_sharpe'],
                     'gate_neighbours': min(neighbour) > 0}
            row |= gates | {'stable': all(gates.values())}
            rows.append(row)
            edge_rows.append(edge.assign(rule=rule.key, universe=name))
    table = pd.DataFrame(rows)
    for name in panels:
        part = table.loc[table.universe.eq(name)]
        chosen = part.loc[part.stable].sort_values('sharpe', ascending=False).head(TOP)
        for _, row in chosen.iterrows():
            frozen.append(freeze(row, 'candidate'))
        if chosen.empty:
            # Amendment, written after the development results and before any holdout return: with no stable
            # rule, also test the rule closest to stable (most gates passed, then development alpha).
            passed = part[list(GATES)].sum(axis=1)
            nearest = part.assign(passed=passed).sort_values(['passed', 'alpha'], ascending=False).iloc[0]
            frozen.append(freeze(nearest, 'near-miss'))
        for rule in references(name):
            if rule.key not in {f['key'] for f in frozen}:
                frozen.append(freeze(part.loc[part.key.eq(rule.key)].iloc[0], 'reference'))
    keys = {f['key'] for f in frozen}
    edges_frame = pd.concat(edge_rows, ignore_index=True)
    return table, frozen, edges_frame.loc[edges_frame.rule.isin(keys)]


def freeze(row, role):
    rule = {k: (int(row[k]) if k in ('hold', 'lag', 'count') else row[k]) for k in Rule.__dataclass_fields__}
    return {'key': row['key'], 'label': row['label'], 'role': role, 'rule': rule,
            'development': {k: float(row[k]) for k in ('sharpe', 'bench_sharpe', 'alpha', 'alpha_low', 'alpha_high',
                                                        'volatility', 'exposure', 'positive_share')},
            'stable': bool(row['stable'])}


# ---------------------------------------------------------------- holdout stage

def leverage(entry, bench_vol):
    return float(min(MAX_LEVERAGE, bench_vol / entry['development']['volatility']))


def evaluate(panels, frozen, grid_table, dev_edges, spy=None):
    """Replay every frozen rule on the holdout: gates, yearly alpha, persistence and descriptive checks."""
    rows, yearly, persistence, instruments, curves = [], [], [], [], {}
    for entry in frozen:
        rule = Rule(**entry['rule'])
        panel = panels[rule.universe]
        h = windows(panel.calendar, panel.calendar[-1])['holdout']
        held, col, entry_idx = panel.held(rule)
        book = pooled(held, panel.excess, panel.slots, panel.cost)
        s, b, rf = book.net.to_numpy(), panel.bench, panel.rf
        row = {'key': rule.key, 'label': rule.label, 'role': entry['role'], 'universe': rule.universe}
        row |= describe(s[h], b[h], rf[h], book.exposure.to_numpy()[h], book.turnover.to_numpy()[h])
        late = pooled(panel.held(rule, late=1)[0], panel.excess, panel.slots, panel.cost).net.to_numpy()
        double = pooled(held, panel.excess, panel.slots, panel.cost, cost_multiple=2).net.to_numpy()
        row['alpha_late'] = alpha_beta(late[h], b[h])[0]
        row['alpha_double_cost'] = alpha_beta(double[h], b[h])[0]
        beta = row['beta']
        years = panel.calendar[h].year
        by_year = pd.Series(s[h] - beta * b[h]).groupby(years).mean() * DAYS
        yearly += [{'key': rule.key, 'year': int(y), 'alpha': a,
                    'excess_return': s[h][years == y].mean() * DAYS,
                    'bench_excess_return': b[h][years == y].mean() * DAYS} for y, a in by_year.items()]
        row['positive_years'] = int(by_year.gt(0).sum())
        row['years'] = int(len(by_year))
        gates = {'gate_sharpe': row['sharpe'] > row['bench_sharpe'], 'gate_interval': row['alpha_low'] > 0,
                 'gate_years': row['positive_years'] >= 8, 'gate_late': row['alpha_late'] > 0,
                 'gate_cost': row['alpha_double_cost'] > 0}
        row |= gates | {'passed': all(gates.values())}
        trials = grid_table.loc[grid_table.universe.eq(rule.universe), 'sharpe'] / np.sqrt(DAYS)
        x = s[h]
        row['deflated_sharpe'] = deflated_sharpe(sharpe(x) / np.sqrt(DAYS), trials.var(ddof=1), len(trials), len(x),
                                                 skew(x), kurtosis(x, fisher=False))
        lev = leverage(entry, np.std(b[windows(panel.calendar, DEV_END)['development']], ddof=1) * np.sqrt(DAYS))
        borrow = np.maximum(0, lev * book.exposure.to_numpy() - 1) * BORROW_SPREAD / DAYS
        levered = lev * s - borrow
        row |= {'leverage': lev, 'levered_cagr': cagr(levered[h], rf[h]),
                'levered_max_drawdown': drawdown(levered[h], rf[h]), 'levered_sharpe': sharpe(levered[h])}
        if panel.u.open is not None:
            excess_open = panel.excess_of(panel.u.open)
            at_open = pooled(held, excess_open, panel.slots, panel.cost).net.to_numpy()
            row['alpha_next_open'] = alpha_beta(at_open[h], panel.benchmark(excess_open)[h])[0]
            row['sharpe_next_open'] = sharpe(at_open[h])
        edge = edges(held, col, entry_idx, panel, h)
        instruments.append(edge.assign(rule=rule.key, universe=rule.universe, sample='holdout'))
        before = dev_edges.loc[dev_edges.rule.eq(rule.key), ['instrument', 'events', 'edge']]
        both = before.merge(edge, on='instrument', suffixes=('_dev', '_holdout'))
        both = both.loc[both.events_dev.ge(MIN_EVENTS) & both.events_holdout.ge(MIN_EVENTS)].dropna()
        if len(both) >= 6:
            third = len(both) // 3
            ranked = both.sort_values('edge_dev', ascending=False)
            persistence.append({'key': rule.key, 'label': rule.label, 'instruments': len(both),
                                'spearman': spearmanr(both.edge_dev, both.edge_holdout).statistic,
                                'top_third_holdout_edge': ranked.edge_holdout.iloc[:third].mean(),
                                'bottom_third_holdout_edge': ranked.edge_holdout.iloc[-third:].mean(),
                                'positive_share_holdout': both.edge_holdout.gt(0).mean()})
        rows.append(row)
        curves[rule.key] = pd.Series(s[h] + rf[h], index=panel.calendar[h])
    for name, panel in panels.items():
        h = windows(panel.calendar, panel.calendar[-1])['holdout']
        curves[f'{name}/benchmark'] = pd.Series(panel.bench[h] + panel.rf[h], index=panel.calendar[h])
        rows.append({'key': f'{name}/benchmark', 'label': f'Equal-weight {name} benchmark', 'role': 'benchmark',
                     'universe': name} | describe(panel.bench[h], panel.bench[h], panel.rf[h], interval=False))
    if spy is not None:
        panel = panels['etf']
        h = windows(panel.calendar, panel.calendar[-1])['holdout']
        x = panel.excess[:, list(panel.u.close.columns).index('SPY')]
        rows.append({'key': 'spy', 'label': 'SPY buy-and-hold', 'role': 'benchmark', 'universe': 'etf'}
                    | describe(x[h], panel.bench[h], panel.rf[h], interval=False))
    return (pd.DataFrame(rows), pd.DataFrame(yearly), pd.DataFrame(persistence),
            pd.concat(instruments, ignore_index=True), curves)


def figure(curves, frozen, path):
    import matplotlib
    import matplotlib.ticker
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6), sharey=False)
    for ax, name, title in zip(axes, ('etf', 'stock'), ('26 ETFs', 'S&P 500 stocks, point-in-time members')):
        for entry in frozen:
            if entry['rule']['universe'] != name:
                continue
            curve = (1 + curves[entry['key']]).cumprod()
            ax.plot(curve.index, curve, lw=1.0, ls=':' if entry['role'] == 'reference' else '-',
                    label=entry['label'])
        bench = (1 + curves[f'{name}/benchmark']).cumprod()
        ax.plot(bench.index, bench, color='black', lw=2, label='Equal-weight benchmark')
        ax.set_yscale('log')
        ax.yaxis.set_major_locator(matplotlib.ticker.FixedLocator([0.5, 0.75, 1, 1.5, 2, 3, 4]))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'\\${v:g}'))
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, frameon=False)
    fig.suptitle('Growth of $1, January 2015 to December 2026, after costs', fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def survivorship(panel, holds=9):
    """Event returns of the plain buy setup on stocks, split by whether the stock is in the final roster.

    Each event compounds the stock's return from the entry close to the exit close and subtracts the
    equal-weight member benchmark over the same sessions. Added after the holdout; descriptive only.
    """
    final = panel.u.member.iloc[-1].to_numpy()
    growth = np.cumsum(np.log1p(panel.excess + panel.rf[:, None]), axis=0)
    bench = np.cumsum(np.log1p(panel.bench + panel.rf))
    rows = []
    for bars in ('daily', 'weekly'):
        col, entry, exit_ = panel.trades(Rule('stock', bars, 'buy', 'any', 'any', holds))
        excess = np.expm1(growth[exit_, col] - growth[entry, col]) - np.expm1(bench[exit_] - bench[entry])
        frame = pd.DataFrame({'bars': bars, 'excess': excess, 'in_final_roster': final[col],
                              'sample': np.where(panel.calendar[entry] >= HOLDOUT, 'holdout', 'development')})
        frame = frame.loc[panel.calendar[entry] >= FIRST]
        for keys, part in [((s, 'all'), g) for s, g in frame.groupby('sample')] + [
                ((s, 'in final roster' if f else 'left the index'), g)
                for (s, f), g in frame.groupby(['sample', 'in_final_roster'])]:
            rows.append({'bars': bars, 'sample': keys[0], 'stocks': keys[1], 'events': len(part),
                         'mean_excess': part.excess.mean(), 'median_excess': part.excess.median(),
                         'hit_rate': part.excess.gt(0).mean()})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- pre-1995 follow-up

def full_trades(panel, universe):
    """The weekly buy setup's trades that have their full 9 weeks inside the data."""
    rule = Rule(universe, *EARLY_RULE)
    col, entry, exit_ = panel.trades(rule)
    keep = panel.week[entry] + rule.hold < len(panel.week_first)
    return col[keep], entry[keep], exit_[keep]


def growth(panel):
    """Cumulative log growth of each security and of the benchmark, T-bill included."""
    return (np.cumsum(np.log1p(panel.excess + panel.rf[:, None]), axis=0),
            np.cumsum(np.log1p(panel.bench + panel.rf)))


def index_signal(panel, draws=10_000, seed=41):
    """Test 1: setups' 9-week index returns against random sets of weekly entries."""
    hold = EARLY_RULE[-1]
    _, entry, exit_ = full_trades(panel, 'index')
    g = growth(panel)[0][:, 0]
    weeks = np.arange(TREND['weekly'], len(panel.week_first) - hold)
    base = np.expm1(g[panel.week_first[weeks + hold]] - g[panel.week_first[weeks]])
    excess = np.expm1(g[exit_] - g[entry]) - base.mean()
    null = base[np.random.default_rng(seed).integers(0, len(base), (draws, len(excess)))].mean(1) - base.mean()
    return {'events': len(excess), 'weeks': len(base), 'mean_excess': excess.mean(),
            'median_excess': float(np.median(excess)), 'hit_rate': float((excess > 0).mean()),
            'mean_9_week_return': base.mean(), 'p_value': float((null >= excess.mean()).mean()),
            'first_signal': panel.calendar[entry[0]].date().isoformat()}


def index_overlay(panel):
    """Test 2: hold the index at 1x, and 2x for the 9 weeks after each setup, against the 1x hold."""
    held = panel.held(Rule('index', *EARLY_RULE))[0][:, 0]
    x = panel.excess[:, 0]
    weight = 1.0 + held
    turnover = np.abs(np.diff(weight, prepend=1.0))
    s = weight * x - turnover * panel.cost
    w = panel.calendar >= OVERLAY_START
    return describe(s[w], x[w], panel.rf[w], weight[w], turnover[w])


def stock_signal(panel, draws=2000, seed=41):
    """Test 3: setups' 9-week excess over the equal-weight members, resampling signal weeks."""
    col, entry, exit_ = full_trades(panel, 'stock')
    g, b = growth(panel)
    excess = np.expm1(g[exit_, col] - g[entry, col]) - np.expm1(b[exit_] - b[entry])
    _, week = np.unique(panel.week[entry - 1], return_inverse=True)
    sums, counts = np.bincount(week, excess), np.bincount(week)
    pick = np.random.default_rng(seed).integers(0, len(sums), (draws, len(sums)))
    low, high = np.percentile(sums[pick].sum(1) / counts[pick].sum(1), [2.5, 97.5])
    return {'events': len(excess), 'signal_weeks': len(sums), 'mean_excess': excess.mean(),
            'median_excess': float(np.median(excess)), 'hit_rate': float((excess > 0).mean()),
            'mean_low': low, 'mean_high': high}


def stock_book(panel):
    """Test 4: the scan's pooled book over the sessions with a historical roster."""
    held = panel.held(Rule('stock', *EARLY_RULE))[0]
    book = pooled(held, panel.excess, panel.slots, panel.cost)
    w = panel.u.member.any(axis=1).to_numpy()
    return describe(book.net.to_numpy()[w], panel.bench[w], panel.rf[w], book.exposure.to_numpy()[w],
                    book.turnover.to_numpy()[w])


def early(index, stock):
    tests = {'index_signal': index_signal(index), 'index_overlay': index_overlay(index),
             'stock_signal': stock_signal(stock), 'stock_book': stock_book(stock)}
    passed = {
        'index_signal': tests['index_signal']['mean_excess'] > 0 and tests['index_signal']['p_value'] < 0.05,
        'index_overlay': tests['index_overlay']['alpha_low'] > 0
        and tests['index_overlay']['sharpe'] > tests['index_overlay']['bench_sharpe'],
        'stock_signal': tests['stock_signal']['mean_low'] > 0,
        'stock_book': tests['stock_book']['alpha_low'] > 0
        and tests['stock_book']['sharpe'] > tests['stock_book']['bench_sharpe'],
    }
    passed = {k: bool(v) for k, v in passed.items()}
    edge = passed['index_signal'] and passed['stock_signal']
    return {'tests': tests, 'passed': passed, 'edge': edge,
            'strategy': edge and (passed['index_overlay'] or passed['stock_book'])}


def run_early(args):
    """The pre-1995 follow-up: freezes ^GSPC and ^IRX under <raw>-early and writes early.json once."""
    raw = args.raw.with_name(args.raw.name + '-early')
    path = args.output / 'early.json'
    if path.exists():
        raise FileExistsError(f'{path}: the pre-1995 follow-up already ran; it runs once')
    if args.fetch:
        raw.mkdir(parents=True, exist_ok=True)
        for symbol in ('^GSPC', '^IRX'):
            fetch(symbol, start=EARLY_START, end=EARLY_STOCK_END).to_csv(raw_path(raw, symbol), index=False)
    frames = {s: pd.read_csv(raw_path(raw, s), parse_dates=['date'], index_col='date') for s in ('^GSPC', '^IRX')}
    calendar = frames['^GSPC'].index
    rf = t_bill(frames['^IRX'].close, calendar)
    index = Universe('index', frames['^GSPC'][['adj_close']].rename(columns={'adj_close': '^GSPC'}), rf)
    index = index.cut(pd.Timestamp(EARLY_INDEX_END))
    stocks = calendar[(calendar >= EARLY_STOCK_START) & (calendar <= pd.Timestamp(EARLY_STOCK_END))]
    stock = load_stocks(args.archive, rf, until=pd.Timestamp(EARLY_STOCK_END), start=EARLY_STOCK_START,
                        calendar=stocks)
    result = early(Panel(index), Panel(stock))
    args.output.mkdir(parents=True, exist_ok=True)
    record = {'protocol': 'docs/td9-scan-protocol.md#follow-up-on-pre-1995-data',
              'inputs': {s: {'file': raw_path(raw, s).name, 'sha256': file_digest(raw_path(raw, s)),
                             'first': frames[s].index[0].date().isoformat(),
                             'last': frames[s].index[-1].date().isoformat()} for s in frames},
              'archive_sha256': ARCHIVE_HASHES} | result
    path.write_text(json.dumps(record, indent=2, default=float) + '\n')
    print(json.dumps(result, indent=1, default=float))


# ---------------------------------------------------------------- command line

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('stage', choices=('development', 'holdout', 'survivorship', 'early'))
    parser.add_argument('--archive', type=Path, required=True, help='directory with the S&P 500 archive files')
    parser.add_argument('--raw', type=Path, default=Path('data/td9-scan/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/td9-scan'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo inputs first')
    args = parser.parse_args()
    check_archive(args.archive)
    if args.stage == 'early':
        run_early(args)
        return
    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        for symbol in INPUTS:
            fetch(symbol, start=FETCH_START, end=FETCH_END).to_csv(raw_path(args.raw, symbol), index=False)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    frozen_path = out / 'frozen.json'
    inputs = {s: {'file': raw_path(args.raw, s).name, 'sha256': file_digest(raw_path(args.raw, s))} for s in INPUTS}

    if args.stage == 'development':
        if frozen_path.exists():
            raise FileExistsError(f'{frozen_path}: the development stage already ran; it runs once')
        etf, bars = load_etfs(args.raw, until=DEV_END)
        stock = load_stocks(args.archive, t_bill(bars['^IRX'].close, bars['^IRX'].index), until=DEV_END)
        panels = {'etf': Panel(etf), 'stock': Panel(stock)}
        table, frozen, dev_edges = develop(panels)
        table.to_csv(out / 'grid.csv', index=False, float_format='%.6g')
        dev_edges.to_csv(out / 'development_edges.csv', index=False, float_format='%.6g')
        frozen_path.write_text(json.dumps({'protocol': 'docs/td9-scan-protocol.md', 'inputs': inputs,
                                           'archive_sha256': ARCHIVE_HASHES, 'frozen': frozen}, indent=2) + '\n')
        view = table.groupby(['universe', 'bars', 'side'])[['stable', 'gate_interval', 'gate_halves', 'gate_breadth',
                                                            'gate_sharpe', 'gate_neighbours']].sum()
        print(view.to_string())
        print(json.dumps([{k: f[k] for k in ('key', 'role', 'stable')} | f['development'] for f in frozen],
                         indent=1, default=float))
        return

    if args.stage == 'survivorship':
        _, bars = load_etfs(args.raw)
        stock = Panel(load_stocks(args.archive, t_bill(bars['^IRX'].close, bars['^IRX'].index)))
        table = survivorship(stock)
        table.to_csv(out / 'survivorship.csv', index=False, float_format='%.6g')
        print(table.to_string(float_format=lambda x: f'{x:,.4f}'))
        return

    if not frozen_path.exists():
        raise FileNotFoundError(f'{frozen_path}: run the development stage first')
    if (out / 'holdout.csv').exists():
        raise FileExistsError(f'{out / "holdout.csv"}: the holdout stage already ran; it runs once')
    record = json.loads(frozen_path.read_text())
    if record['inputs'] != inputs:
        raise ValueError('the Yahoo inputs changed since the development stage')
    etf, bars = load_etfs(args.raw)
    stock = load_stocks(args.archive, t_bill(bars['^IRX'].close, bars['^IRX'].index))
    panels = {'etf': Panel(etf), 'stock': Panel(stock)}
    grid_table = pd.read_csv(out / 'grid.csv')
    dev_edges = pd.read_csv(out / 'development_edges.csv')
    metrics, yearly, persistence, instruments, curves = evaluate(panels, record['frozen'], grid_table, dev_edges,
                                                                 spy=True)
    metrics.to_csv(out / 'holdout.csv', index=False, float_format='%.6g')
    yearly.to_csv(out / 'yearly.csv', index=False, float_format='%.6g')
    persistence.to_csv(out / 'persistence.csv', index=False, float_format='%.6g')
    instruments.to_csv(out / 'holdout_edges.csv', index=False, float_format='%.6g')
    figure(curves, record['frozen'], out / 'holdout.png')
    summary = {'protocol': 'docs/td9-scan-protocol.md', 'inputs': inputs, 'archive_sha256': ARCHIVE_HASHES,
               'last_session': {k: p.calendar[-1].date().isoformat() for k, p in panels.items()},
               'passed': metrics.loc[metrics.passed.eq(True), 'key'].tolist()}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    cols = ['key', 'sharpe', 'bench_sharpe', 'alpha', 'alpha_low', 'alpha_high', 'positive_years', 'alpha_late',
            'alpha_double_cost', 'cagr', 'bench_cagr', 'exposure', 'passed']
    print(metrics[[c for c in cols if c in metrics]].to_string(float_format=lambda x: f'{x:,.3f}'))
    print(persistence.to_string(float_format=lambda x: f'{x:,.3f}'))


if __name__ == '__main__':
    main()
