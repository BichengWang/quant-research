"""Replay the Turtle rules on 23 ETFs (docs/turtle-protocol.md).

`Rules` holds every parameter of a Turtle system; `SYSTEMS` are the original System 1 and System 2,
which the frozen study runs unchanged. The optimizer (`python -m optimizer turtle`) searches `Rules`.

    python -m experiments.turtle.study --fetch --raw data/turtle/raw --output data/turtle/run
"""

import argparse
import json
import math
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.market_state.daily import file_digest
from experiments.sharpe_scan.study import bootstrap_sharpe, fetch, raw_path, sharpe, t_bill

# symbol -> (complex, sector): the rules' loosely and closely correlated groups, in processing order.
GROUPS = {
    'SPY': ('equities', 'us_equity'), 'QQQ': ('equities', 'us_equity'), 'IWM': ('equities', 'us_equity'),
    'EFA': ('equities', 'intl_equity'), 'EEM': ('equities', 'intl_equity'), 'EWJ': ('equities', 'intl_equity'),
    'VNQ': ('equities', 'real_estate'),
    'TLT': ('rates', 'treasuries'), 'IEF': ('rates', 'treasuries'),
    'LQD': ('rates', 'credit'), 'HYG': ('rates', 'credit'),
    'GLD': ('metals', 'precious_metals'), 'SLV': ('metals', 'precious_metals'),
    'USO': ('energy', 'energy'), 'UNG': ('energy', 'energy'), 'DBC': ('energy', 'energy'),
    'DBA': ('agriculture', 'agriculture'),
    'FXE': ('currencies', 'european_fx'), 'FXB': ('currencies', 'european_fx'), 'FXF': ('currencies', 'european_fx'),
    'FXA': ('currencies', 'commodity_fx'), 'FXC': ('currencies', 'commodity_fx'),
    'FXY': ('currencies', 'yen'),
}
SYMBOLS = tuple(GROUPS)
INPUTS = SYMBOLS + ('^IRX',)
START = pd.Timestamp('2008-01-02')
SUBPERIOD = pd.Timestamp('2015-01-01')
END = date(2026, 12, 4)
CAPITAL = 1_000_000.0
RISK = 0.01
COST_BP = 5.0


@dataclass(frozen=True)
class Rules:
    """Every parameter of one Turtle system. The defaults are the original System 2."""
    entry: int = 55                  # enter on a break of the prior `entry` sessions' high or low
    exit: int = 20                   # leave on a break of the prior `exit` sessions' opposite extreme
    skip_after_winner: bool = False  # System 1: skip a breakout when the previous one would have won
    failsafe: int = 55               # with the skip rule: enter on this longer breakout instead
    n_length: int = 20               # Wilder average of the true range that sets N
    risk: float = RISK               # share of the sizing account one unit gains or loses per N
    stop_n: float = 2.0              # stop distance behind the latest fill, in N
    add_n: float = 0.5               # move beyond the previous fill that adds a unit, in N
    max_units: int = 4               # units per ETF
    shorts: bool = True              # take short breakouts
    max_sector: int = 6              # units in one direction per sector (closely correlated)
    max_complex: int = 10            # units in one direction per complex (loosely correlated)
    max_direction: int = 12          # units in one direction across the portfolio

    def __post_init__(self):
        if min(self.entry, self.exit, self.n_length, self.max_units, self.max_sector, self.max_complex,
               self.max_direction) < 1:
            raise ValueError('windows and unit limits must be positive')
        if self.skip_after_winner and self.failsafe <= self.entry:
            raise ValueError('the failsafe breakout must be longer than the entry breakout')
        if not (0 < self.risk and 0 < self.stop_n and 0 < self.add_n):
            raise ValueError('risk, stop and add distances must be positive')

    @property
    def windows(self) -> tuple[int, ...]:
        return tuple(sorted({self.entry, self.exit} | ({self.failsafe} if self.skip_after_winner else set())))


SYSTEMS = {
    'system1': Rules(entry=20, exit=10, skip_after_winner=True, failsafe=55),
    'system2': Rules(entry=55, exit=20),
}
WINDOWS = tuple(sorted({w for rules in SYSTEMS.values() for w in rules.windows}))
CANDIDATES = ('system1', 'system2', 'combined')
# case -> (execution mode, cost per side in bp, risk per unit). The last two were added after the frozen
# run lost System 1's account, to show the same rules at lower leverage; they are not part of the verdict.
CASES = {'net': ('stop', COST_BP, RISK), 'gross': ('stop', 0.0, RISK), 'cost_2x': ('stop', 2 * COST_BP, RISK),
         'close_confirmed': ('close', COST_BP, RISK),
         'risk_0.5pct': ('stop', COST_BP, 0.005), 'risk_0.25pct': ('stop', COST_BP, 0.0025)}
DAYS = 252


# ---------------------------------------------------------------- inputs

def load(raw):
    bars = {}
    for symbol in INPUTS:
        path = raw_path(raw, symbol)
        if not path.exists():
            raise FileNotFoundError(f'{path}: run with --fetch to freeze Yahoo inputs')
        bars[symbol] = pd.read_csv(path, parse_dates=['date'], index_col='date')
    return bars


def wilder_n(true_range, length=20):
    """Seed with the mean of the first `length` true ranges, then N = ((length - 1) N + TR) / length."""
    values = true_range.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) >= length:
        n = values[:length].mean()
        out[length - 1] = n
        for i in range(length, len(values)):
            n = ((length - 1) * n + values[i]) / length
            out[i] = n
    return pd.Series(out, index=true_range.index)


def indicators(bars, windows=WINDOWS, n_length=20):
    """Total-return-adjusted prices, N through the previous bar and channels of the prior bars.

    Computed on the security's own sessions. `prev_*` columns are the same values one bar earlier,
    for the close-confirmed replay that acts at the open after the close that triggered it.
    """
    scale = bars.adj_close / bars.close
    frame = pd.DataFrame({'open': bars.open * scale, 'high': bars.high * scale, 'low': bars.low * scale,
                          'close': bars.adj_close})
    previous = frame.close.shift(1)
    true_range = (pd.concat([frame.high, previous], axis=1).max(axis=1)
                  - pd.concat([frame.low, previous], axis=1).min(axis=1))
    frame['n'] = wilder_n(true_range, n_length).shift(1)
    frame['prev_close'] = previous
    return with_channels(frame, windows)


def with_channels(frame, windows):
    """Add the high and low of the prior `w` bars, and their values one bar earlier, for each window."""
    columns = {}
    for w in windows:
        high, low = frame.high.rolling(w).max().shift(1), frame.low.rolling(w).min().shift(1)
        columns |= {f'hi{w}': high, f'lo{w}': low, f'prev_hi{w}': high.shift(1), f'prev_lo{w}': low.shift(1)}
    return frame.assign(**columns)


def prepare(bars, calendar, windows=WINDOWS, n_length=20):
    return {symbol: indicators(bars[symbol], windows, n_length).reindex(calendar)
            for symbol in SYMBOLS if symbol in bars}


def view(frame, mode, windows):
    """Arrays the simulator reads: a price path to test triggers against and the levels for it.

    In `stop` mode the path is the session's own range and orders fill at the level or a worse open.
    In `close` mode the path is the previous close, tested against levels before it, and fills at the open.
    """
    if mode == 'stop':
        columns = {'hi': 'high', 'lo': 'low', **{f'{s}{w}': f'{s}{w}' for w in windows for s in ('hi', 'lo')}}
    elif mode == 'close':
        columns = {'hi': 'prev_close', 'lo': 'prev_close',
                   **{f'{s}{w}': f'prev_{s}{w}' for w in windows for s in ('hi', 'lo')}}
    else:
        raise ValueError(f'unknown mode {mode!r}')
    out = {key: frame[column].to_numpy(dtype=float) for key, column in columns.items()}
    for key in ('open', 'close', 'n'):
        out[key] = frame[key].to_numpy(dtype=float)
    return out


# ---------------------------------------------------------------- rules

def sizing_account(equity, base):
    """The year's opening equity, cut 20% for each full 10% the account is below it."""
    if equity >= base:
        return base
    steps = math.floor((base - equity) / (0.1 * base) + 1e-9)
    return base * 0.8 ** steps


@dataclass(slots=True)
class Position:
    direction: int       # +1 long, -1 short
    unit_shares: float
    n0: float            # N at the first entry: sets the add spacing and stop distance
    units: int
    last_fill: float
    stop: float
    entry_day: pd.Timestamp
    entry_price: float
    cash_flow: float     # realized cash in and out of the trade, after costs


@dataclass(slots=True)
class Shadow:
    """System 1's hypothetical trade on every 20-session breakout, used to skip after winners."""
    direction: int
    entry: float
    stop: float


class Session:
    """One session's prices for one ETF, with stop-order or next-open fills."""

    __slots__ = ('mode', 'open', 'hi', 'lo')

    def __init__(self, mode, open_, hi, lo):
        self.mode, self.open, self.hi, self.lo = mode, open_, hi, lo

    def rise(self, level, strict=False):
        """Fill price of a buy stop at `level`, or None if the path never reaches it."""
        if self.hi > level or (not strict and self.hi == level):
            return self.open if self.mode == 'close' else max(self.open, level)
        return None

    def fall(self, level, strict=False):
        if self.lo < level or (not strict and self.lo == level):
            return self.open if self.mode == 'close' else min(self.open, level)
        return None

    def cross(self, direction, level, strict=False):
        return self.rise(level, strict) if direction > 0 else self.fall(level, strict)

    def breakout(self, high, low=None):
        """Direction and fill of a channel breakout; the level nearer the open fills first.
        Without `low`, only upside breakouts count."""
        up = self.rise(high, strict=True)
        down = None if low is None else self.fall(low, strict=True)
        if up is not None and down is not None:
            return (1, up) if abs(self.open - high) <= abs(self.open - low) else (-1, down)
        if up is not None:
            return 1, up
        if down is not None:
            return -1, down
        return None


def simulate(markets, rf, rules, mode='stop', cost_bp=COST_BP, capital=CAPITAL, start=START, end=None,
             label='turtle'):
    """Replay one Turtle system from cash over the sessions of `rf` from `start` through `end`.

    `markets` maps symbol -> indicator frame on the same calendar as `rf`, with channels for every
    window in `rules.windows` and N of length `rules.n_length`. Returns the daily book, the closed
    trades and an audit of open positions and rule events. An account whose equity reaches zero
    stops trading there and stays at zero; the audit records the session and deficit.
    """
    index = rf.index
    first = index.searchsorted(start)
    last = len(index) if end is None else index.searchsorted(end, side='right')
    symbols = [s for s in SYMBOLS if s in markets]
    views = [view(markets[s], mode, rules.windows) for s in symbols]
    groups = [GROUPS[s] for s in symbols]
    rate = rf.to_numpy(dtype=float)
    ready = f'lo{max(rules.windows)}'  # every level the rules read exists once the longest one does
    positions = [None] * len(symbols)
    shadows = [None] * len(symbols)
    last_winner = [False] * len(symbols)
    last_close = [math.nan] * len(symbols)
    for m, v in enumerate(views):  # marks before the start, for ETFs that skip the first session
        seen = v['close'][:first + 1]
        seen = seen[~np.isnan(seen)]
        if len(seen):
            last_close[m] = seen[-1]
    cost_rate = cost_bp / 1e4
    cash, equity, base = capital, capital, capital
    rows, trades = [], []
    audit = {'same_session_stops': 0, 'blocked_orders': 0, 'skipped_breakouts': 0, 'failsafe_signals': 0}

    def room(m, direction):
        """Whether one more unit in `direction` fits every limit."""
        complex_, sector = groups[m]
        held = positions[m]
        if held is not None and held.units >= rules.max_units:
            return False
        total = same_sector = same_complex = 0
        for k, p in enumerate(positions):
            if p is None or p.direction != direction:
                continue
            total += p.units
            same_complex += p.units if groups[k][0] == complex_ else 0
            same_sector += p.units if groups[k][1] == sector else 0
        return (total < rules.max_direction and same_complex < rules.max_complex
                and same_sector < rules.max_sector)

    def trade(position, shares, price):
        nonlocal cash
        cost = abs(shares * price) * cost_rate
        cash -= shares * price + cost
        position.cash_flow -= shares * price + cost
        return cost

    def close(m, price, day, reason):
        p = positions[m]
        cost = trade(p, -p.direction * p.units * p.unit_shares, price)
        trades.append({
            'symbol': symbols[m], 'system': label, 'direction': p.direction,
            'entry_day': p.entry_day.date().isoformat(), 'exit_day': day.date().isoformat(),
            'entry_price': p.entry_price, 'exit_price': price, 'units': p.units, 'reason': reason,
            'pnl': p.cash_flow, 'r_multiple': p.cash_flow / (rules.stop_n * p.n0 * p.unit_shares),
        })
        positions[m] = None
        return cost

    entry_hi, entry_lo = f'hi{rules.entry}', f'lo{rules.entry}'
    exit_hi, exit_lo = f'hi{rules.exit}', f'lo{rules.exit}'
    for i in range(first, last):
        day = index[i]
        cash *= 1 + rate[i]
        if i == first or day.year != index[i - 1].year:
            base = equity
        account = sizing_account(equity, base)
        traded_cost = 0.0
        for m, v in enumerate(views):
            o, hi, lo, n = v['open'][i], v['hi'][i], v['lo'][i], v['n'][i]
            if math.isnan(o) or math.isnan(hi) or math.isnan(lo) or math.isnan(n) or math.isnan(v[ready][i]):
                continue
            s = Session(mode, o, hi, lo)
            p = positions[m]
            if p is not None:
                channel = v[exit_lo][i] if p.direction > 0 else v[exit_hi][i]
                level = max(p.stop, channel) if p.direction > 0 else min(p.stop, channel)
                fill = s.cross(-p.direction, level)
                if fill is not None:
                    traded_cost += close(m, fill, day, 'stop' if level == p.stop else 'exit')

            signal = None
            if rules.skip_after_winner:
                # Every entry breakout, taken or not, starts a hypothetical trade without added units.
                shadow = shadows[m]
                if shadow is not None:
                    channel = v[exit_lo][i] if shadow.direction > 0 else v[exit_hi][i]
                    level = max(shadow.stop, channel) if shadow.direction > 0 else min(shadow.stop, channel)
                    fill = s.cross(-shadow.direction, level)
                    if fill is not None:
                        last_winner[m] = level != shadow.stop and (fill - shadow.entry) * shadow.direction > 0
                        shadows[m] = None
                if shadows[m] is None:
                    breakout = s.breakout(v[entry_hi][i], v[entry_lo][i])
                    if breakout is not None:
                        direction, fill = breakout
                        if not last_winner[m]:
                            signal = breakout if direction > 0 or rules.shorts else None
                        elif positions[m] is None:
                            audit['skipped_breakouts'] += 1
                        shadows[m] = Shadow(direction, fill, fill - direction * rules.stop_n * n)
                        if mode == 'stop' and s.cross(-direction, shadows[m].stop) is not None:
                            last_winner[m], shadows[m] = False, None
                if signal is None and positions[m] is None:
                    signal = s.breakout(v[f'hi{rules.failsafe}'][i],
                                        v[f'lo{rules.failsafe}'][i] if rules.shorts else None)
                    audit['failsafe_signals'] += signal is not None
            else:
                signal = s.breakout(v[entry_hi][i], v[entry_lo][i] if rules.shorts else None)

            acted = False
            if positions[m] is None and signal is not None:
                direction, fill = signal
                if room(m, direction):
                    p = positions[m] = Position(direction, rules.risk * account / n, n, 1, fill,
                                                fill - direction * rules.stop_n * n, day, fill, 0.0)
                    traded_cost += trade(p, direction * p.unit_shares, fill)
                    acted = True
                else:
                    audit['blocked_orders'] += 1
            p = positions[m]
            if p is not None and not (acted and mode == 'close'):  # one order per open
                while p.units < rules.max_units:
                    fill = s.cross(p.direction, p.last_fill + p.direction * p.n0 * rules.add_n)
                    if fill is None:
                        break
                    if not room(m, p.direction):
                        audit['blocked_orders'] += 1
                        break
                    traded_cost += trade(p, p.direction * p.unit_shares, fill)
                    p.units += 1
                    p.last_fill, p.stop = fill, fill - p.direction * rules.stop_n * p.n0
                    acted = True
                    if mode == 'close':
                        break
            # A daily bar cannot order the session's extremes: assume the stop came after the fill.
            if acted and p is not None and mode == 'stop' and s.cross(-p.direction, p.stop) is not None:
                audit['same_session_stops'] += 1
                traded_cost += close(m, p.stop, day, 'same_session_stop')

        gross = net = 0.0
        long_units = short_units = 0
        for m, p in enumerate(positions):
            c = views[m]['close'][i]
            if not math.isnan(c):
                last_close[m] = c
            if p is None:
                continue
            value = p.direction * p.units * p.unit_shares * last_close[m]
            gross, net = gross + abs(value), net + value
            long_units += p.units if p.direction > 0 else 0
            short_units += p.units if p.direction < 0 else 0
        equity = cash + net
        if equity <= 0:
            audit['ruined'], audit['deficit'] = day.date().isoformat(), equity
            positions = [None] * len(symbols)
            rows.append((day, 0.0, 0.0, 0.0, traded_cost, 0, 0))
            break
        rows.append((day, equity, gross / equity, net / equity, traded_cost, long_units, short_units))

    book = pd.DataFrame(rows, columns=['date', 'equity', 'gross_exposure', 'net_exposure', 'cost',
                                       'long_units', 'short_units']).set_index('date')
    book = book.reindex(index[first:last], fill_value=0)
    audit['open_positions'] = {symbols[m]: p.direction * p.units for m, p in enumerate(positions) if p}
    return book, pd.DataFrame(trades), audit


# ---------------------------------------------------------------- statistics

def excess(equity, rf, capital):
    previous = equity.shift(1).fillna(capital)
    return (equity / previous - 1 - rf.reindex(equity.index)).where(previous > 0)


def summarize(equity, rf, capital, book=None):
    """Statistics of an equity curve; returns after an account reaches zero are left out."""
    returns = excess(equity, rf, capital).dropna()
    low, high = bootstrap_sharpe(returns.to_numpy())
    years = len(equity) / DAYS
    out = {
        'start': equity.index[0].date().isoformat(), 'end': equity.index[-1].date().isoformat(),
        'sessions': len(equity), 'sharpe': sharpe(returns), 'sharpe_low': low, 'sharpe_high': high,
        'cagr': (equity.iloc[-1] / capital) ** (1 / years) - 1,
        'excess_return': returns.mean() * DAYS, 'volatility': returns.std(ddof=1) * np.sqrt(DAYS),
        'max_drawdown': float(1 - (equity / equity.cummax().clip(lower=capital)).min()),
    }
    if book is not None:
        out |= {'gross_exposure': book.gross_exposure.mean(), 'peak_gross_exposure': book.gross_exposure.max(),
                'net_exposure': book.net_exposure.mean(), 'cost_share': book.cost.sum() / capital}
    return out


def trade_stats(trades):
    if trades.empty:
        return {'trades': 0}
    wins, losses = trades.pnl[trades.pnl > 0], trades.pnl[trades.pnl <= 0]
    return {
        'trades': len(trades), 'win_rate': len(wins) / len(trades),
        'win_loss_ratio': wins.mean() / -losses.mean() if len(wins) and len(losses) else math.nan,
        'mean_r': trades.r_multiple.mean(), 'best_r': trades.r_multiple.max(), 'worst_r': trades.r_multiple.min(),
        'long_share': (trades.direction > 0).mean(),
    }


def slice_equity(equity, since):
    """Rebase an equity curve so a later sample starts from the capital it had at the prior close."""
    before = equity.loc[equity.index < since]
    later = equity.loc[equity.index >= since]
    return later, (before.iloc[-1] if len(before) else CAPITAL)


def combine(first, second):
    """Two never-rebalanced accounts with half the capital each, as one book."""
    equity = (first.equity + second.equity) / 2
    out = pd.DataFrame({'equity': equity, 'cost': (first.cost + second.cost) / 2})
    for column in ('gross_exposure', 'net_exposure'):
        out[column] = (first[column] * first.equity + second[column] * second.equity) / (2 * equity)
    return out


# ---------------------------------------------------------------- study

def benchmarks(bars, calendar):
    """Total-return equity of SPY and of an equal-weight basket rebalanced every session, no costs."""
    adj = pd.DataFrame({s: bars[s].adj_close for s in SYMBOLS}).reindex(calendar)
    returns = adj.pct_change(fill_method=None).loc[calendar >= START]
    return {'spy_buy_and_hold': CAPITAL * (1 + returns.SPY.fillna(0)).cumprod(),
            'equal_weight_basket': CAPITAL * (1 + returns.mean(axis=1).fillna(0)).cumprod()}


def run(bars):
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    rf = t_bill(bars['^IRX'].close, calendar)
    markets = prepare(bars, calendar)
    missing = [s for s in SYMBOLS if markets[s].n.loc[START:].isna().iloc[0]]
    if missing:
        raise ValueError(f'no N on {START.date()} for {missing}')
    curves, books, trades, audits = {}, {}, {}, {}
    for case, (mode, cost_bp, risk) in CASES.items():
        for system, rules in SYSTEMS.items():
            book, closed, audit = simulate(markets, rf, replace(rules, risk=risk), mode, cost_bp, label=system)
            curves[system, case], books[system, case] = book.equity, book
            trades[system, case], audits[system, case] = closed, audit
        books['combined', case] = combine(books['system1', case], books['system2', case])
        curves['combined', case] = books['combined', case].equity
    for name, equity in benchmarks(bars, calendar).items():
        curves[name, 'net'] = equity

    rows = []
    for (name, case), equity in curves.items():
        for sample, since in (('2008-2026', START), ('2015-2026', SUBPERIOD)):
            later, capital = slice_equity(equity, since)
            book = books.get((name, case))
            stats = summarize(later, rf, capital, None if book is None else book.loc[later.index])
            if (name, case) in trades:
                closed = trades[name, case]
                stats |= trade_stats(closed.loc[pd.to_datetime(closed.exit_day) >= since] if len(closed) else closed)
            elif name == 'combined':
                closed = pd.concat([trades['system1', case], trades['system2', case]])
                stats |= trade_stats(closed.loc[pd.to_datetime(closed.exit_day) >= since])
            if case in CASES and name in SYSTEMS:
                stats['ruined'] = audits[name, case].get('ruined')
            rows.append({'strategy': name, 'case': case, 'sample': sample, **stats})
    metrics = pd.DataFrame(rows)

    yearly = []
    for (name, case), equity in curves.items():
        if case not in ('net', 'risk_0.25pct'):
            continue
        returns = excess(equity, rf, CAPITAL).dropna()
        total = equity / equity.shift(1).fillna(CAPITAL) - 1
        for year, values in returns.groupby(returns.index.year):
            yearly.append({'strategy': name, 'case': case, 'year': year, 'sharpe': sharpe(values),
                           'return': (1 + total.loc[values.index]).prod() - 1})
    return {
        'metrics': metrics, 'yearly': pd.DataFrame(yearly),
        'trades': pd.concat([trades[s, 'net'] for s in SYSTEMS], ignore_index=True),
        'daily': pd.DataFrame({name if case == 'net' else f'{name}_{case}': equity
                               for (name, case), equity in curves.items() if case in ('net', 'risk_0.25pct')}),
        'audits': {f'{s}/{c}': a for (s, c), a in audits.items()},
    }


def verdicts(metrics):
    full = metrics.query("case == 'net' and sample == '2008-2026'").set_index('strategy')
    bar = max(full.sharpe['spy_buy_and_hold'], full.sharpe['equal_weight_basket'])
    return {name: {'sharpe': full.sharpe[name], 'interval_95': [full.sharpe_low[name], full.sharpe_high[name]],
                   'works': bool(full.sharpe_low[name] > 0),
                   'beats_buy_and_hold': bool(full.sharpe_low[name] > 0 and full.sharpe[name] > bar)}
            for name in CANDIDATES}


def figure(daily, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    styles = {
        'system1': ('System 1 (20/10)', {'linewidth': 1.1}),
        'system2': ('System 2 (55/20)', {'linewidth': 1.1}),
        'combined': ('Both systems', {'color': 'black', 'linewidth': 2.2}),
        'combined_risk_0.25pct': ('Both systems at 0.25% risk per unit (added after the run)',
                                  {'color': 'black', 'linestyle': ':', 'linewidth': 1.6}),
        'spy_buy_and_hold': ('SPY held', {'linestyle': '--', 'linewidth': 1.1}),
        'equal_weight_basket': ('Equal-weight basket', {'linestyle': '--', 'linewidth': 1.1}),
    }
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    for name, (label, style) in styles.items():
        ax.plot(daily.index, daily[name] / CAPITAL, label=label, **style)
    ax.set_yscale('log')
    ax.set_ylabel('Growth of $1, total return after costs (log scale)')
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--raw', type=Path, default=Path('data/turtle/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/turtle/run'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo inputs first')
    args = parser.parse_args()

    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        for symbol in INPUTS:
            fetch(symbol, end=END).to_csv(raw_path(args.raw, symbol), index=False)
    bars = load(args.raw)
    result = run(bars)

    args.output.mkdir(parents=True, exist_ok=True)
    result['metrics'].to_csv(args.output / 'metrics.csv', index=False, float_format='%.6g')
    result['yearly'].to_csv(args.output / 'yearly.csv', index=False, float_format='%.6g')
    result['trades'].to_csv(args.output / 'trades.csv', index=False, float_format='%.6g')
    result['daily'].to_csv(args.output / 'daily_equity.csv', float_format='%.2f')
    figure(result['daily'], args.output / 'equity.png')
    summary = {
        'protocol': 'docs/turtle-protocol.md',
        'inputs': {symbol: {'file': raw_path(args.raw, symbol).name,
                            'sha256': file_digest(raw_path(args.raw, symbol)),
                            'first': bars[symbol].index[0].date().isoformat(),
                            'last': bars[symbol].index[-1].date().isoformat()} for symbol in INPUTS},
        'verdicts': verdicts(result['metrics']),
        'audits': result['audits'],
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    table = result['metrics'].query("case == 'net'").set_index(['strategy', 'sample'])
    print(table[['sharpe', 'sharpe_low', 'sharpe_high', 'cagr', 'volatility', 'max_drawdown',
                 'gross_exposure']].to_string(float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps(summary['verdicts'], indent=1, default=float))


if __name__ == '__main__':
    main()
