"""Momentum and low-volatility tilts inside the historical S&P 500 (docs/sp500-factor-tilts-protocol.md).

Every arm, parameter, cost and verdict is fixed by the protocol; nothing here is tuned. The
development stage replays 1970–2014 on prices cut at the end of 2014 and freezes its settings; the
holdout stage replays 2015–2026 once.

    python -m experiments.factor_tilts.study development --archive data/sp500-source --fetch
    python -m experiments.factor_tilts.study holdout --archive data/sp500-source
"""

import argparse
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.data import Panel, last_valid
from backtest.engine import Execution, run
from backtest.metrics import alpha_beta, cagr, max_drawdown
from backtest.strategies import decision_days, on
from backtest.validation import lookahead, sharpe_interval, spa
from experiments.market_state.daily import file_digest
from experiments.sharpe_scan.study import fetch, raw_path, t_bill
from experiments.td9_scan.study import check_archive, load_stocks
from experiments.weekly_indicators.study import ARCHIVE_HASHES

PROTOCOL = 'docs/sp500-factor-tilts-protocol.md'
LOAD_START = pd.Timestamp('1968-01-01')
DEV_START, DEV_END = pd.Timestamp('1970-02-02'), pd.Timestamp('2014-12-31')
HOLDOUT_START, HOLDOUT_END = pd.Timestamp('2015-01-02'), pd.Timestamp('2026-12-02')
FETCH_START, FETCH_END = date(1968, 1, 1), date(2026, 12, 4)
SKIP, LOOKBACK, STALE = 21, 252, 5          # 12–1 momentum; a close may be up to 5 sessions old
VOL_WINDOW, VOL_MIN = 252, 200              # volatility window and the returns it needs
ARMS = {'ew': ('ew', 0), 'mom50': ('mom', 50), 'mom100': ('mom', 100), 'lowvol50': ('lowvol', 50),
        'lowvol100': ('lowvol', 100), 'combo50': ('combo', 50), 'combo100': ('combo', 100)}
RANKED = [a for a in ARMS if a != 'ew']
SURVIVOR_ARMS = ('mom50', 'lowvol50', 'combo50')
COST_BP, SENSITIVITY_BP = 5.0, (0.0, 10.0, 20.0)
CAPITAL = 1_000_000.0
DAYS = 252
REPS, SPA_REPS, SEED = 2000, 1000, 0
LOOKAHEAD_CUTOFFS = 8
HIGH_MOVE, LOW_MOVE = 1.0, -0.6             # daily moves treated as possible data errors
DELIST_LOSS = 0.30                          # Shumway (1997) delisting return
PERIODS = {'holdout': {'2015-2019': ('2015-01-02', '2019-12-31'), '2020-2026': ('2020-01-02', '2026-12-02')},
           'development': {'1970s': ('1970-02-02', '1979-12-31'), '1980s': ('1980-01-02', '1989-12-31'),
                           '1990s': ('1990-01-02', '1999-12-31'), '2000s': ('2000-01-03', '2009-12-31'),
                           '2010-2014': ('2010-01-04', '2014-12-31')}}
SETTINGS = {'protocol': PROTOCOL, 'arms': {k: list(v) for k, v in ARMS.items()}, 'skip': SKIP, 'lookback': LOOKBACK,
            'stale': STALE, 'vol_window': VOL_WINDOW, 'vol_min': VOL_MIN, 'cost_bp': COST_BP,
            'sensitivity_bp': list(SENSITIVITY_BP), 'development': [str(DEV_START.date()), str(DEV_END.date())],
            'holdout': [str(HOLDOUT_START.date()), str(HOLDOUT_END.date())], 'reps': REPS, 'spa_reps': SPA_REPS,
            'seed': SEED}


# ---------------------------------------------------------------- inputs

@dataclass
class Data:
    panel: Panel              # adjusted closes as open, close and adjusted close; no separate dividends
    member: pd.DataFrame      # index membership on each session
    spy: pd.Series            # SPY's adjusted close, NaN before 1995
    rf: pd.Series             # T-bill return per session


def sessions(archive, until):
    dates = pd.read_parquet(archive / 'prices.parquet', columns=['date'],
                            filters=[('date', '>=', LOAD_START), ('date', '<=', until)]).date
    return pd.DatetimeIndex(np.sort(dates.unique()))


def load(archive, irx, until=HOLDOUT_END):
    """The archive's members and adjusted closes from 1968 through `until`, on its own session calendar."""
    calendar = sessions(archive, until)
    rf_source = t_bill(irx, irx.index)
    stocks = load_stocks(archive, rf_source, until=until, start=LOAD_START, calendar=calendar)
    close = stocks.close.sort_index(axis=1)
    spy = pd.read_parquet(archive / 'prices.parquet', columns=['date', 'adj_close'],
                          filters=[('ticker', '==', 'SPY'), ('date', '<=', until)])
    spy = spy.set_index('date').adj_close.reindex(calendar)
    return Data(book(close), stocks.member[close.columns], spy, stocks.rf)


def book(close):
    """A backtest panel that trades and marks at the adjusted close, so dividends are in the price."""
    dividend = close * 0.0
    return Panel(close, close, close, dividend)


def load_irx(raw):
    path = raw_path(raw, '^IRX')
    if not path.exists():
        raise FileNotFoundError(f'{path}: run with --fetch to freeze ^IRX')
    return pd.read_csv(path, parse_dates=['date'], index_col='date').close


# ---------------------------------------------------------------- arms

def signals(close):
    """12–1 momentum and 252-session volatility at each session, NaN where the history is too short."""
    recent = close.ffill(limit=STALE)
    momentum = recent.shift(SKIP) / recent.shift(LOOKBACK) - 1
    volatility = close.pct_change(fill_method=None).rolling(VOL_WINDOW, min_periods=VOL_MIN).std()
    return momentum, volatility


@dataclass(frozen=True, eq=False)
class Tilt:
    """Equal weights in the `top` index members by `signal` at each month-end; `top` 0 holds every member."""
    signal: str                                       # 'ew', 'mom', 'lowvol' or 'combo'
    top: int = 0
    member: pd.DataFrame = field(default=None, repr=False)

    def weights(self, panel: Panel) -> pd.DataFrame:
        decide = decision_days(panel.days, 'month')
        close = panel.adjusted_close
        member = self.member.reindex(index=panel.days, columns=panel.symbols, fill_value=False)
        eligible = (member & close.notna())[decide]
        if self.signal != 'ew':
            momentum, volatility = (s[decide] for s in signals(close))
            eligible &= momentum.notna() & volatility.notna()
            momentum, calm = momentum.where(eligible), (-volatility).where(eligible)
            score = {'mom': momentum, 'lowvol': calm,
                     'combo': (momentum.rank(axis=1, pct=True) + calm.rank(axis=1, pct=True)) / 2}[self.signal]
            eligible = score.rank(axis=1, ascending=False, method='first') <= self.top   # ties: column order
        held = eligible.astype(float)
        weights = held.div(held.sum(axis=1).replace(0.0, np.nan), axis=0).fillna(0.0)
        return on(weights.reindex(panel.days), decide)


def arms(member, only=None):
    """Every arm of the protocol; `only` restricts them to a set of tickers (survivorship)."""
    if only is not None:
        member = member.copy()
        member.loc[:, ~member.columns.isin(only)] = False
    return {name: Tilt(signal, top, member) for name, (signal, top) in ARMS.items()}


def execution(cost_bp):
    return Execution(capital=CAPITAL, fee=0.0, slippage=0.0, fee_bps=cost_bp, fractional=True)


def check_causal(strategies, panel):
    for name, strategy in strategies.items():
        mismatches = lookahead(strategy, panel, cutoffs=LOOKAHEAD_CUTOFFS)
        if len(mismatches):
            raise RuntimeError(f'{name}: {len(mismatches)} decisions changed on a truncated panel\n{mismatches.head()}')


# ---------------------------------------------------------------- statistics

def annual_sharpe(x):
    x = np.asarray(x, float)
    sd = x.std(ddof=1)
    return float(x.mean() / sd * np.sqrt(DAYS)) if sd > 0 else np.nan


def sharpe_difference(x, y, reps=REPS, seed=SEED):
    """Sharpe of excess returns x minus that of y, with a paired stationary-bootstrap 95% interval."""
    from arch.bootstrap import StationaryBootstrap, optimal_block_length
    x, y = np.asarray(x, float), np.asarray(y, float)
    block = max(1.0, float(optimal_block_length(x - y)['stationary'].iloc[0]))
    bootstrap = StationaryBootstrap(block, x, y, seed=seed)
    low, high = bootstrap.conf_int(lambda a, b: np.array([annual_sharpe(a) - annual_sharpe(b)]),
                                   reps=reps, method='percentile')[:, 0]
    return annual_sharpe(x) - annual_sharpe(y), float(low), float(high)


def spy_returns(price, index):
    """SPY's close-to-close returns over `index`, bought with the arms at the first close; None before 1995."""
    returns = price.pct_change(fill_method=None).reindex(index)
    if returns.isna().all():
        return None
    if pd.notna(price.get(index[0])):
        returns.iloc[0] = 0.0
    return returns


def describe(r, rf, equity=None, turnover=None, holdings=None):
    total = float((1 + r).prod() - 1)
    wealth = equity if equity is not None else CAPITAL * (1 + r).cumprod()
    row = {'first_day': r.index[0].date().isoformat(), 'last_day': r.index[-1].date().isoformat(),
           'sessions': len(r), 'cagr': cagr(total, r.index[0], r.index[-1]),
           'volatility': float(r.std(ddof=1) * np.sqrt(DAYS)), 'sharpe': annual_sharpe(r - rf),
           'max_drawdown': max_drawdown(wealth, CAPITAL)}
    if turnover is not None:
        row['turnover'] = float(turnover.mean() * DAYS)
    if holdings is not None:
        row['holdings'] = float(holdings.mean())
    return row


def relative(r, b, rf, prefix, intervals=True):
    """Active return, tracking error, IR, Sharpe difference and CAPM alpha of r against benchmark b."""
    keep = b.notna()
    r, b, rf = r[keep], b[keep], rf[keep]
    active = r - b
    alpha, beta = alpha_beta(r - rf, b - rf)
    row = {'active': float(active.mean() * DAYS), 'tracking_error': float(active.std(ddof=1) * np.sqrt(DAYS)),
           'ir': annual_sharpe(active), 'sharpe_diff': annual_sharpe(r - rf) - annual_sharpe(b - rf),
           'alpha': alpha, 'beta': beta, 'first_day': r.index[0].date().isoformat()}
    if intervals:
        ir = sharpe_interval(active.to_numpy(), reps=REPS, seed=SEED)
        _, low, high = sharpe_difference((r - rf).to_numpy(), (b - rf).to_numpy())
        row |= {'ir_low': ir['low'], 'ir_high': ir['high'], 'sharpe_diff_low': low, 'sharpe_diff_high': high}
    return {f'{prefix}_{k}': v for k, v in row.items()}


def forced_exits(result, panel):
    """Positions the engine sold after a stock's last close: count, and the delisting-loss bound a year."""
    trades = result.trades
    if trades.empty:
        return 0, 0.0
    last = pd.Series(panel.days[np.maximum(last_valid(panel.close), 0)], index=panel.symbols)
    gone = trades.loc[trades.day.to_numpy() > last.reindex(trades.symbol).to_numpy()]
    if gone.empty:
        return 0, 0.0
    share = (gone.shares.abs() * gone.price).to_numpy() / result.equity.shift(1).reindex(gone.day).to_numpy()
    years = len(result.returns) / DAYS
    return len(gone), float(np.nansum(share) * DELIST_LOSS / years)


def extreme_return(result, panel):
    """Return a year the arm earned on held stock-days that moved above +100% or below −60%."""
    moves = panel.close.pct_change(fill_method=None).reindex(result.returns.index)
    weights = result.weights.shift(1)
    flagged = moves.where((moves > HIGH_MOVE) | (moves < LOW_MOVE))
    return float((weights * flagged).sum().sum() / (len(result.returns) / DAYS))


def decisions(strategy, panel):
    """The strategy's decision rows only, which is all the engine reads."""
    return strategy.weights(panel).dropna(how='all')


def evaluate(data, strategies, start, end, window):
    """Replay every arm at every cost; one metrics row per arm and cost, plus the 5 bp daily returns.

    Bootstrap intervals and the delisting and data-error diagnostics are computed at 5 bp only.
    """
    weights = {name: decisions(s, data.panel) for name, s in strategies.items()}
    rows, daily = [], {}
    for cost in (COST_BP, *SENSITIVITY_BP):
        primary = cost == COST_BP
        returns = {}
        for name in strategies:                         # 'ew' first: the others are compared with it
            result = run(data.panel, weights[name], execution(cost), start=start, end=end)
            r = result.returns
            rf = data.rf.reindex(r.index)
            if name == 'ew':
                spy = spy_returns(data.spy, r.index)
            row = {'window': window, 'arm': name, 'cost_bp': cost}
            row |= describe(r, rf, result.equity, result.turnover, (result.shares != 0).sum(axis=1))
            if spy is not None:
                row |= relative(r, spy, rf, 'spy', primary)
            if name != 'ew':
                row |= relative(r, returns['ew'], rf, 'ew', primary)
            if primary:
                row['forced_exits'], row['delisting_bound'] = forced_exits(result, data.panel)
                row['extreme_return'] = extreme_return(result, data.panel)
            rows.append(row)
            returns[name] = r
            del result
        if primary:
            daily = dict(returns) | ({'spy': spy} if spy is not None else {})
    if spy is not None:                                 # SPY itself, from its first return in the window
        r = spy.dropna()
        rows.append({'window': window, 'arm': 'spy', 'cost_bp': np.nan} | describe(r, data.rf.reindex(r.index)))
    return pd.DataFrame(rows), pd.DataFrame(daily)


def spa_tests(daily, window):
    out = {}
    models = daily[RANKED]
    out['ew'] = spa(daily['ew'], models, reps=SPA_REPS, seed=SEED)
    if 'spy' in daily:
        keep = daily['spy'].notna()
        out['spy'] = spa(daily['spy'][keep], models[keep], reps=SPA_REPS, seed=SEED) | {
            'first_day': keep[keep].index[0].date().isoformat()}
    return {f'{window}_vs_{k}': v for k, v in out.items()}


def periods(daily, rf, window):
    rows = []
    for label, (first, last) in PERIODS[window].items():
        part = daily.loc[first:last]
        for name in daily:
            if name == 'spy' and part[name].isna().all():
                continue
            r = part[name].dropna()
            row = {'window': window, 'period': label, 'arm': name} | describe(r, rf.reindex(r.index))
            if name not in ('ew', 'spy'):
                row |= relative(r, part['ew'].reindex(r.index), rf.reindex(r.index), 'ew', False)
                if 'spy' in part and part['spy'].notna().all():
                    row |= relative(r, part['spy'], rf.reindex(r.index), 'spy', False)
            rows.append(row)
    return pd.DataFrame(rows)


def monthly(daily):
    return (1 + daily).resample('ME').prod(min_count=1) - 1


def yearly(daily):
    return (1 + daily).resample('YE').prod(min_count=1) - 1


# ---------------------------------------------------------------- verdicts

def verdicts(holdout, development, tests):
    primary = holdout.loc[(holdout.cost_bp == COST_BP) & holdout.arm.isin(RANKED)].set_index('arm')
    dev = development.loc[(development.cost_bp == COST_BP) & development.arm.isin(RANKED)].set_index('arm')
    return {
        'tilt_beats_index': bool(tests['holdout_vs_spy']['consistent'] < 0.05),
        'arms_beating_spy': sorted(primary.index[primary.spy_ir_low > 0]),
        'arms_better_sharpe_than_spy': sorted(primary.index[primary.spy_sharpe_diff_low > 0]),
        'arms_better_than_ew': sorted(primary.index[primary.ew_ir_low > 0]),
        'arms_replicating_on_development': sorted(dev.index[dev.ew_ir_low > 0]),
    }


def figure(dev_daily, hold_daily, path):
    import matplotlib
    import matplotlib.ticker
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    colors = {'mom': 'tab:red', 'lowvol': 'tab:blue', 'combo': 'tab:purple'}
    names = {'mom': 'Momentum', 'lowvol': 'Low volatility', 'combo': 'Combined'}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8))
    for ax, daily, title in ((axes[0], dev_daily, 'Development, February 1970 to December 2014'),
                             (axes[1], hold_daily, 'Holdout, January 2015 to December 2026')):
        for name in RANKED:
            signal, top = ARMS[name]
            curve = (1 + daily[name]).cumprod()
            ax.plot(curve.index, curve, color=colors[signal], lw=1.1, ls='-' if top == 50 else ':',
                    label=f'{names[signal]}, {top} stocks')
        ax.plot(daily.index, (1 + daily['ew']).cumprod(), color='black', lw=1.6, label='Equal-weight members')
        if daily is hold_daily:
            ax.plot(daily.index, (1 + daily['spy']).cumprod(), color='tab:gray', lw=1.6, label='SPY')
        ax.set_yscale('log')
        ax.yaxis.set_major_locator(matplotlib.ticker.LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f'\\${v:g}'))
        ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
        ax.set_title(title, fontsize=10)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7, frameon=False, ncol=2)
    fig.suptitle('Growth of $1 after 5 bp a side, S&P 500 members as of each month-end', fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- command line

def write(frame, path):
    frame.to_csv(path, index=False, float_format='%.6g')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('stage', choices=('development', 'holdout'))
    parser.add_argument('--archive', type=Path, required=True, help='directory with the S&P 500 archive files')
    parser.add_argument('--raw', type=Path, default=Path('data/factor-tilts/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/factor-tilts'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze ^IRX first')
    args = parser.parse_args()
    check_archive(args.archive)
    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        fetch('^IRX', start=FETCH_START, end=FETCH_END).to_csv(raw_path(args.raw, '^IRX'), index=False)
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    frozen_path = out / 'frozen.json'
    inputs = {'^IRX': {'file': raw_path(args.raw, '^IRX').name, 'sha256': file_digest(raw_path(args.raw, '^IRX'))},
              'archive': ARCHIVE_HASHES}
    irx = load_irx(args.raw)

    if args.stage == 'development':
        if frozen_path.exists():
            raise FileExistsError(f'{frozen_path}: the development stage already ran; it runs once')
        data = load(args.archive, irx.loc[:DEV_END], until=DEV_END)
        strategies = arms(data.member)
        check_causal(strategies, data.panel)
        table, daily = evaluate(data, strategies, DEV_START, DEV_END, 'development')
        tests = spa_tests(daily, 'development')
        write(table, out / 'development.csv')
        write(periods(daily, data.rf, 'development'), out / 'development_periods.csv')
        monthly(daily).rename_axis('month').to_csv(out / 'development_monthly.csv', float_format='%.8g')
        daily.rename_axis('day').to_csv(out / 'development_daily.csv', float_format='%.10g')
        frozen_path.write_text(json.dumps({'settings': SETTINGS, 'inputs': inputs, 'spa': tests}, indent=2) + '\n')
        view = table.loc[table.cost_bp == COST_BP, ['arm', 'cagr', 'sharpe', 'max_drawdown', 'turnover',
                                                    'ew_active', 'ew_ir', 'ew_ir_low', 'ew_ir_high']]
        print(view.to_string(index=False, float_format=lambda x: f'{x:,.3f}'))
        print(json.dumps(tests, indent=1))
        return

    if not frozen_path.exists():
        raise FileNotFoundError(f'{frozen_path}: run the development stage first')
    if (out / 'holdout.csv').exists():
        raise FileExistsError(f'{out / "holdout.csv"}: the holdout stage already ran; it runs once')
    record = json.loads(frozen_path.read_text())
    if record['settings'] != SETTINGS or record['inputs'] != inputs:
        raise ValueError('the settings or inputs changed since the development stage')
    data = load(args.archive, irx)
    strategies = arms(data.member)
    check_causal(strategies, data.panel)
    table, daily = evaluate(data, strategies, HOLDOUT_START, HOLDOUT_END, 'holdout')
    tests = record['spa'] | spa_tests(daily, 'holdout')
    development = pd.read_csv(out / 'development.csv')
    dev_daily = pd.read_csv(out / 'development_daily.csv', parse_dates=['day'], index_col='day')

    final = data.member.columns[data.member.iloc[-1].to_numpy()]
    survivors = {k: v for k, v in arms(data.member, only=final).items() if k in SURVIVOR_ARMS}
    survivor_rows = []
    for window, (start, end) in {'development': (DEV_START, DEV_END), 'holdout': (HOLDOUT_START, HOLDOUT_END)}.items():
        for name, strategy in survivors.items():
            r = run(data.panel, decisions(strategy, data.panel), execution(COST_BP), start=start, end=end).returns
            survivor_rows.append({'window': window, 'arm': name, 'roster': 'final roster only'}
                                 | describe(r, data.rf.reindex(r.index)))

    write(table, out / 'holdout.csv')
    daily.rename_axis('day').to_csv(out / 'holdout_daily.csv', float_format='%.10g')
    write(pd.concat([pd.read_csv(out / 'development_periods.csv'), periods(daily, data.rf, 'holdout')]),
          out / 'periods.csv')
    write(pd.DataFrame(survivor_rows), out / 'survivorship.csv')
    both = pd.concat([dev_daily, daily])
    monthly(both).rename_axis('month').to_csv(out / 'monthly.csv', float_format='%.8g')
    years = yearly(both)
    years.index = years.index.year
    years.rename_axis('year').to_csv(out / 'yearly.csv', float_format='%.6g')
    figure(dev_daily, daily, out / 'equity.png')
    summary = {'protocol': PROTOCOL, 'inputs': inputs, 'settings': SETTINGS, 'spa': tests,
               'verdicts': verdicts(table, development, tests)}
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    view = table.loc[table.cost_bp == COST_BP, ['arm', 'cagr', 'sharpe', 'max_drawdown', 'turnover', 'spy_active',
                                                'spy_ir', 'spy_ir_low', 'spy_ir_high', 'ew_ir', 'ew_ir_low']]
    print(view.to_string(index=False, float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps(summary['spa'] | summary['verdicts'], indent=1))


if __name__ == '__main__':
    main()
