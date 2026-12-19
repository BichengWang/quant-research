"""Test six newer strategies on data their authors did not see (docs/new-strategies-protocol.md).

Every rule, parameter, cost, window and gate is fixed by the protocol; nothing here is tuned.

    python -m experiments.new_strategies.study --archive data/sp500-source --fetch \
        --raw data/new-strategies/raw --output data/new-strategies/run
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.market_state.daily import file_digest
from experiments.sharpe_scan.study import (bootstrap_draws, btc_sessions, fetch, ibs_weights, lagged, load_yahoo,
                                           raw_path, rsi2_weights, sharpe, summarize, t_bill, weighted)
from experiments.td9_scan.study import check_archive
from experiments.weekly_indicators.study import ARCHIVE_HASHES

SECTORS = ('XLB', 'XLE', 'XLF', 'XLI', 'XLK', 'XLP', 'XLU', 'XLV', 'XLY')
SYMBOLS = ('SPY', 'IEF', 'ETH-USD', '^IRX') + SECTORS
END = pd.Timestamp('2026-11-30')
ETF_BP, STOCK_BP = 2.0, 5.0            # ether pays the Sharpe scan's 10 bp bitcoin cost inside btc_sessions
TARGET = 0.6
BANDS = np.arange(26) / 1000           # threshold bands 0.0%, 0.1%, ..., 2.5%
THRESHOLD_SCALE = 0.015
READ_FROM = pd.Timestamp('2008-01-01')  # the archive misses 14%-47% of its opens in each year from 1995 to 2007
CANDIDATES = ('rebalancing', 'treasury_month_end', 'eth_trend', 'ibs_sectors', 'rsi2_sectors', 'daytime_reversal')
LABELS = {'rebalancing': 'Front-running 60/40 rebalancers', 'treasury_month_end': "IEF over each month's last 3 days",
          'eth_trend': 'Ether above its 50-day average', 'ibs_sectors': 'IBS on 9 sector ETFs',
          'rsi2_sectors': 'RSI(2) on 9 sector ETFs', 'daytime_reversal': 'S&P 500 daytime-reversal deciles'}
WINDOWS = {  # candidate: (test window, earlier replication window)
    'rebalancing': (('2023-03-20', END), ('2002-08-01', '2023-03-17')),
    'treasury_month_end': (('2019-01-01', END), ('2002-08-01', '2018-12-31')),
    'eth_trend': ((None, END), None),
    'ibs_sectors': (('2015-01-01', END), ('1999-01-01', '2014-12-31')),
    'rsi2_sectors': (('2015-01-01', END), ('1999-01-01', '2014-12-31')),
    'daytime_reversal': (('2018-01-01', END), ('2010-01-01', '2017-12-31')),
}


# ---------------------------------------------------------------- calendar

def month_position(sessions):
    """Each session's place in its month, counted from the first session and back from the last (both from 1)."""
    month = sessions.to_period('M')
    series = sessions.to_series()
    return (series.groupby(month).cumcount() + 1, series.groupby(month).cumcount(ascending=False) + 1)


# ---------------------------------------------------------------- rebalancing (Harvey, Mazzoleni and Melone 2025)

def drift(weight, equity, bond):
    """Equity weight of a stock/bond portfolio after one session's returns."""
    grown = weight * (1 + equity)
    return grown / (grown + (1 - weight) * (1 + bond))


def rebalancing_signals(equity, bond):
    """Threshold and Calendar signals: a 60/40 portfolio's drifted equity weight minus 60% at each close.

    Threshold averages 26 portfolios, each reset to 60% at the close of a day its drift reaches its band.
    Calendar resets to 60% at the close of each month's last session.
    """
    sessions = equity.index
    _, from_end = month_position(sessions)
    month_last = (from_end == 1).to_numpy()
    e, b = equity.to_numpy(), bond.to_numpy()
    threshold, calendar = np.full(len(sessions), np.nan), np.full(len(sessions), np.nan)
    bands, monthly, live = np.full(len(BANDS), TARGET), TARGET, False
    for i in range(len(sessions)):
        if np.isnan(e[i]) or np.isnan(b[i]):
            if live:
                raise ValueError(f'missing SPY or IEF return on {sessions[i].date()}')
            continue
        live = True
        drifted = drift(bands, e[i], b[i])
        threshold[i] = drifted.mean() - TARGET
        bands = np.where(np.abs(drifted - TARGET) >= BANDS, TARGET, drifted)
        monthly = drift(monthly, e[i], b[i])
        calendar[i] = monthly - TARGET
        if month_last[i]:
            monthly = TARGET
    return pd.Series(threshold, index=sessions), pd.Series(calendar, index=sessions)


def rebalancing_weights(equity, bond):
    """Long SPY and short IEF in weight ½ (−Threshold ÷ 1.5% + M), the paper's Section 4 strategy."""
    threshold, calendar = rebalancing_signals(equity, bond)
    from_start, from_end = month_position(equity.index)
    week4, first = (from_end <= 5).to_numpy(), (from_start == 1).to_numpy()
    modified = np.where(week4, np.sign(-calendar), 0.0)
    modified = np.where(first, np.sign(calendar.shift(4)), modified)
    w = 0.5 * (-threshold / THRESHOLD_SCALE + modified)
    return pd.DataFrame({'SPY': w, 'IEF': -w})


# ---------------------------------------------------------------- month-end Treasuries (Hartley and Schwarz 2019)

def treasury_weights(available):
    """Hold IEF from the close of each month's fourth-to-last session to the close of its last."""
    _, from_end = month_position(available.index)
    return from_end.between(2, 4).astype(float).where(available).to_frame('IEF')


# ---------------------------------------------------------------- daytime reversals (Akbas et al. 2022)

def load_archive(archive, sessions, columns=('open', 'close', 'adj_close')):
    """The given price columns of every archive stock on valid days, and the dated rosters."""
    check_archive(archive)
    read = ['date', 'ticker', 'close', 'adj_close', 'volume'] + [c for c in columns if c not in ('close', 'adj_close')]
    prices = pd.read_parquet(archive / 'prices.parquet', columns=read,
                             filters=[('date', '>=', sessions[0]), ('date', '<=', sessions[-1])])
    no_trade = pd.read_csv(archive / 'no_trade_days.csv', parse_dates=['date'])
    blocked = pd.MultiIndex.from_frame(no_trade[['date', 'ticker']])
    keys = pd.MultiIndex.from_frame(prices[['date', 'ticker']])
    valid = (prices.adj_close.gt(0) & prices.close.gt(0) & prices.volume.gt(0)
             & np.isfinite(prices.adj_close) & ~keys.isin(blocked))
    prices = prices.loc[valid.to_numpy()]
    frames = {column: prices.pivot(index='date', columns='ticker', values=column).reindex(sessions)
              for column in columns}
    if 'open' in frames:
        frames['open'] = frames['open'].where(frames['open'] > 0)
    rosters = pd.read_parquet(archive / 'members.parquet').groupby('date').ticker.agg(tuple)
    return frames, rosters


def abnormal_reversals(frames):
    """ABNR: a month's share of negative daytime reversals ÷ its mean over the previous 12 months."""
    open_, close, adj = frames['open'], frames['close'], frames['adj_close']
    overnight = open_ * adj / close / adj.shift(1) - 1
    daytime = close / open_ - 1
    counted = overnight.notna() & daytime.notna()
    negative = counted & (overnight > 0) & (daytime < 0)
    month = close.index.to_period('M')
    days = counted.groupby(month).sum()
    share = (negative.groupby(month).sum() / days).where(days >= 15)
    base = share.shift(1).rolling(12).mean()
    return share / base.where(base > 0)


def reversal_weights(frames, rosters):
    return decile_weights(abnormal_reversals(frames), frames['close'].index, rosters)


def decile_weights(score, sessions, rosters):
    """At each month's last session, long the top decile of the roster by that month's score and short the bottom.

    `score` has one row per month and one column per ticker. Returns daily weights and the share of each
    roster that had a score.
    """
    _, from_end = month_position(sessions)
    rows, coverage = {}, {}
    for day in sessions[(from_end == 1).to_numpy()]:
        roster_date = rosters.index.asof(day)
        if pd.isna(roster_date):
            continue
        roster = list(rosters.loc[roster_date])
        ranked = score.loc[day.to_period('M')].reindex(roster).dropna()
        coverage[day] = len(ranked) / len(roster)
        k = len(ranked) // 10
        if k == 0:
            continue
        order = ranked.rename('score').rename_axis('ticker').reset_index().sort_values(['score', 'ticker'])
        row = pd.Series(0.0, index=score.columns)
        row[order.ticker.iloc[-k:].to_numpy()] = 0.5 / k
        row[order.ticker.iloc[:k].to_numpy()] = -0.5 / k
        rows[day] = row
    return pd.DataFrame(rows).T.reindex(sessions).ffill(), pd.Series(coverage)


def stock_book(adj_close, weights, rf=None):
    """Book of stock weights; without `rf`, equal-dollar long-short legs whose T-bill cancels."""
    returns = adj_close.ffill().pct_change(fill_method=None)  # 0 after a name's last close
    return weighted(weights, returns, pd.Series(0.0, index=returns.index) if rf is None else rf, STOCK_BP)


# ---------------------------------------------------------------- books

def build(bars, frames, reversal, lag):
    """Each candidate's daily book on the SPY session calendar, with weights applied `lag` sessions late."""
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    irx = bars['^IRX'].close
    rf = t_bill(irx, calendar)
    zero = pd.Series(0.0, index=calendar)
    adj = pd.DataFrame({s: bars[s].adj_close.reindex(calendar) for s in ('SPY', 'IEF') + SECTORS})
    returns = adj.pct_change(fill_method=None)
    sectors = list(SECTORS)
    rsi2 = pd.DataFrame({s: rsi2_weights(adj[s]) / len(SECTORS) for s in SECTORS})
    return {
        'rebalancing': weighted(lagged(rebalancing_weights(returns.SPY, returns.IEF), lag),
                                returns[['SPY', 'IEF']], zero, ETF_BP),
        'treasury_month_end': weighted(lagged(treasury_weights(adj.IEF.notna()), lag), returns[['IEF']], rf, ETF_BP),
        'eth_trend': btc_sessions(bars['ETH-USD'], irx, calendar, lag),
        'ibs_sectors': weighted(lagged(ibs_weights(bars, calendar, SECTORS), lag), returns[sectors], rf, ETF_BP),
        'rsi2_sectors': weighted(lagged(rsi2, lag), returns[sectors], rf, ETF_BP),
        'daytime_reversal': stock_book(frames['adj_close'], lagged(reversal, lag)).reindex(calendar),
    }


def holds(bars):
    """Holding what each timing rule trades, throughout: its bar to beat."""
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    irx = bars['^IRX'].close
    rf = t_bill(irx, calendar)
    adj = pd.DataFrame({s: bars[s].adj_close.reindex(calendar) for s in ('IEF',) + SECTORS})
    returns = adj.pct_change(fill_method=None)
    sectors = (adj[list(SECTORS)].notna() / len(SECTORS)).where(adj[list(SECTORS)].notna())
    sector_book = weighted(sectors, returns[list(SECTORS)], rf, ETF_BP)
    return {
        'treasury_month_end': weighted(pd.DataFrame({'IEF': 1.0}, index=calendar).where(adj[['IEF']].notna()),
                                       returns[['IEF']], rf, ETF_BP),
        'eth_trend': btc_sessions(bars['ETH-USD'], irx, calendar, always=True),
        'ibs_sectors': sector_book,
        'rsi2_sectors': sector_book,
    }


# ---------------------------------------------------------------- statistics

def window(book, bounds):
    start, end = bounds
    return book.loc[start:end].dropna(subset=['gross'])


def holm(p):
    """Holm-adjusted p-values for a dict of raw p-values."""
    names = sorted(p, key=p.get)
    adjusted, running = {}, 0.0
    for rank, name in enumerate(names):
        running = max(running, min(1.0, (len(names) - rank) * p[name]))
        adjusted[name] = running
    return adjusted


def verdict(gate):
    robust = (gate['double_cost_sharpe'] > 0 and gate['late_sharpe'] > 0
              and (gate['hold_sharpe'] is None or gate['sharpe'] >= gate['hold_sharpe']))
    if robust and gate['holm_p'] < 0.05:
        return 'works'
    if robust and gate['interval_95'][0] > 0:
        return 'promising'
    return 'failed'


def evaluate(primary, late, held):
    rows, yearly, gates, raw_p = [], [], {}, {}
    for name in CANDIDATES:
        test_bounds, check_bounds = WINDOWS[name]
        for label, bounds in (('test', test_bounds), ('check', check_bounds)):
            if bounds is None:
                continue
            part = window(primary[name], bounds)
            cases = {'net': (part, 1), 'gross': (part, 0), 'double_cost': (part, 2),
                     'one_session_late': (late[name].reindex(part.index), 1)}
            if name in held:
                cases['hold'] = (held[name].reindex(part.index), 1)
            for case, (book, multiple) in cases.items():
                rows.append({'candidate': name, 'window': label, 'case': case} | summarize(book, multiple))
            net = part.gross - part.cost
            for year, values in net.groupby(net.index.year):
                if len(values) >= 20:
                    yearly.append({'candidate': name, 'window': label, 'year': year, 'sessions': len(values),
                                   'sharpe': sharpe(values), 'excess_return': values.mean() * 252})
            if label == 'test':
                draws = bootstrap_draws(net.to_numpy())
                raw_p[name] = float((draws <= 0).mean())
                gates[name] = {'start': part.index[0].date().isoformat(), 'end': part.index[-1].date().isoformat(),
                               'sharpe': sharpe(net), 'interval_95': list(np.percentile(draws, [2.5, 97.5])),
                               'p': raw_p[name]}
    metrics = pd.DataFrame(rows)
    adjusted = holm(raw_p)
    for name, gate in gates.items():
        test = metrics.query("candidate == @name and window == 'test'").set_index('case').sharpe
        gate.update({'holm_p': adjusted[name], 'double_cost_sharpe': float(test['double_cost']),
                     'late_sharpe': float(test['one_session_late']),
                     'hold_sharpe': float(test['hold']) if 'hold' in test else None})
        gate['verdict'] = verdict(gate)
    return metrics, pd.DataFrame(yearly), gates


def correlations(primary, bars):
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    spy = bars['SPY'].adj_close.pct_change(fill_method=None) - t_bill(bars['^IRX'].close, calendar)
    nets = {}
    for name in CANDIDATES:
        part = window(primary[name], WINDOWS[name][0])
        nets[name] = part.gross - part.cost
    nets['spy'] = spy.loc[min(net.index[0] for net in nets.values()):END]
    return pd.DataFrame(nets).corr(min_periods=250)


def figure(primary, held, gates, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(13, 7.5))
    for ax, name in zip(axes.flat, CANDIDATES, strict=True):
        part = window(primary[name], WINDOWS[name][0])
        ax.plot((1 + part.gross - part.cost).cumprod(), color='tab:blue', lw=1.2, label='Rule, net')
        if name in held:
            hold = held[name].reindex(part.index).dropna(subset=['gross'])
            ax.plot((1 + hold.gross - hold.cost).cumprod(), color='gray', lw=1.0, label='Holding the same instruments')
        gate = gates[name]
        ax.set_title(f"{LABELS[name]}\nSharpe {gate['sharpe']:.2f}: {gate['verdict']}", fontsize=10)
        ax.axhline(1, color='black', lw=0.6)
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'\\${v:.2f}'))
        years = (part.index[-1] - part.index[0]).days / 365.25
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator(1 if years < 6 else 2))
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter('%Y'))
        ax.tick_params(labelsize=8)
        ax.grid(alpha=0.3)
        if name in held:
            ax.legend(fontsize=7, frameon=False, loc='best')
    fig.suptitle('Growth of \\$1 in excess of T-bills over each test window, after costs', fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--archive', type=Path, required=True, help='directory with the S&P 500 archive files')
    parser.add_argument('--raw', type=Path, default=Path('data/new-strategies/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/new-strategies/run'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo inputs first')
    args = parser.parse_args()

    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        for symbol in SYMBOLS:
            fetch(symbol, end=END.date()).to_csv(raw_path(args.raw, symbol), index=False)
    bars = load_yahoo(args.raw, SYMBOLS)
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    if calendar[-1] != END:
        raise ValueError(f'SPY ends on {calendar[-1].date()}, not {END.date()}: month-end positions need the full month')
    frames, rosters = load_archive(args.archive, calendar[calendar >= READ_FROM])
    reversal, coverage = reversal_weights(frames, rosters)
    primary, late, held = build(bars, frames, reversal, 0), build(bars, frames, reversal, 1), holds(bars)
    metrics, yearly, gates = evaluate(primary, late, held)
    stale = reversal.fillna(0).shift(1, fill_value=0).ne(0) & frames['adj_close'].isna()
    audit = {label: {'mean_ranked_roster_share': float(coverage.loc[slice(*bounds)].mean()),
                     'held_position_days_without_price': int(stale.loc[slice(*bounds)].to_numpy().sum())}
             for label, bounds in zip(('test', 'check'), WINDOWS['daytime_reversal'], strict=True)}

    args.output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(args.output / 'metrics.csv', index=False, float_format='%.6g')
    yearly.to_csv(args.output / 'yearly.csv', index=False, float_format='%.6g')
    pd.DataFrame({name: book.gross - book.cost for name, book in primary.items()}).rename_axis('date').to_csv(
        args.output / 'daily_net.csv', float_format='%.8g')
    correlation = correlations(primary, bars)
    correlation.to_csv(args.output / 'correlation.csv', float_format='%.3f')
    figure(primary, held, gates, args.output / 'test.png')
    summary = {
        'protocol': 'docs/new-strategies-protocol.md',
        'inputs': {symbol: {'file': raw_path(args.raw, symbol).name, 'sha256': file_digest(raw_path(args.raw, symbol)),
                            'first': bars[symbol].index[0].date().isoformat(),
                            'last': bars[symbol].index[-1].date().isoformat()} for symbol in SYMBOLS},
        'archive_sha256': ARCHIVE_HASHES,
        'reversal_audit': audit,
        'gates': gates,
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    view = metrics.query("case in ('net', 'hold')").set_index(['candidate', 'window', 'case'])[
        ['start', 'end', 'sharpe', 'excess_return', 'volatility', 'max_drawdown', 'exposure', 'turnover']]
    print(view.to_string(float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps(gates, indent=1, default=float))


if __name__ == '__main__':
    main()
