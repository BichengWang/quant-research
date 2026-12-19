"""Scan published daily strategies for a net Sharpe ratio above 2 (docs/sharpe-scan-protocol.md).

Every rule, parameter, cost and gate is fixed by the protocol; nothing here is tuned.

    python -m experiments.sharpe_scan.study --archive data/sp500-source --fetch \
        --raw data/sharpe-scan/raw --output data/sharpe-scan/run
"""

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import kurtosis, norm, skew

from experiments.market_state.daily import file_digest
from experiments.weekly_indicators.study import ARCHIVE_HASHES
from quant_research.market import yahoo_chart

SYMBOLS = ('SPY', 'QQQ', 'IWM', 'DIA', 'EFA', 'EEM', 'TLT', 'IEF', 'GLD', 'DBC', 'VNQ', 'SVXY',
           'BTC-USD', '^VIX', '^VIX3M', '^IRX')
IBS_ETFS = ('SPY', 'QQQ', 'IWM', 'DIA')
TSMOM_ETFS = ('SPY', 'EFA', 'EEM', 'TLT', 'IEF', 'GLD', 'DBC', 'VNQ')
FIRST = pd.Timestamp('1995-01-01')
HOLDOUT = pd.Timestamp('2015-01-01')
END = date(2026, 12, 4)
ARCHIVE_END = pd.Timestamp('2026-12-02')
ETF_BP, SVXY_BP, STOCK_BP, BTC_BP = 2.0, 5.0, 5.0, 10.0
STRATEGIES = ('overnight_spy', 'ibs_etf', 'rsi2_spy', 'tom_spy', 'vrp_svxy', 'tsmom_etf', 'btc_trend',
              'reversal_sp500', 'combo')
TRIALS = len(STRATEGIES)
DAYS = 252


# ---------------------------------------------------------------- inputs

def fetch(symbol, start=date(1990, 1, 1), end=END):
    """Daily OHLC and adjusted close from Yahoo, dated in the exchange's time zone."""
    result = yahoo_chart(symbol, start, end)
    zone = ZoneInfo(result['meta']['exchangeTimezoneName'])
    quote = result['indicators']['quote'][0]
    frame = pd.DataFrame({
        'date': [datetime.fromtimestamp(t, zone).date() for t in result['timestamp']],
        'open': quote['open'], 'high': quote['high'], 'low': quote['low'], 'close': quote['close'],
        'adj_close': result['indicators']['adjclose'][0]['adjclose'],
    }).dropna()
    frame = frame.loc[frame.date.le(end)].drop_duplicates('date', keep='last')
    return frame.loc[frame[['open', 'high', 'low', 'close', 'adj_close']].gt(0).all(axis=1)]


def raw_path(raw, symbol):
    return raw / f"{symbol.replace('^', '')}.csv"


def load_yahoo(raw, symbols=SYMBOLS):
    bars = {}
    for symbol in symbols:
        path = raw_path(raw, symbol)
        if not path.exists():
            raise FileNotFoundError(f'{path}: run with --fetch to freeze Yahoo inputs')
        bars[symbol] = pd.read_csv(path, parse_dates=['date'], index_col='date')
    return bars


def load_archive(source):
    for name, expected in ARCHIVE_HASHES.items():
        if file_digest(source / name) != expected:
            raise ValueError(f'{source / name}: SHA-256 differs from the frozen archive')
    prices = pd.read_parquet(source / 'prices.parquet',
                             columns=['date', 'ticker', 'adj_close', 'volume'],
                             filters=[('date', '>=', pd.Timestamp('1994-06-01'))])
    members = pd.read_parquet(source / 'members.parquet')
    no_trade = pd.read_csv(source / 'no_trade_days.csv', parse_dates=['date'])
    return prices, members, no_trade


# ---------------------------------------------------------------- accounting

def weighted(weights, returns, rf, cost_bp):
    """Book weights set at each close and held to the next close.

    `weights` is NaN until the rule can first act and 0 when flat. Returns a frame with the
    excess return before costs, costs, traded weight and gross exposure, NaN before the first
    held session. A trade at close t is charged on session t+1, alongside the return it buys.
    """
    target = weights.fillna(0)
    held = target.shift(1, fill_value=0)
    excess = returns.sub(rf, axis=0)
    if (held.ne(0) & excess.isna()).to_numpy().any():
        raise ValueError('a position is held across a missing return')
    trades = target.diff().abs()
    trades.iloc[0] = target.iloc[0].abs()
    trades = trades.shift(1, fill_value=0)
    started = weights.notna().any(axis=1).shift(1, fill_value=False).cummax()
    frame = pd.DataFrame({
        'gross': (held * excess.fillna(0)).sum(axis=1),
        'cost': trades.mul(cost_bp).sum(axis=1) / 1e4,
        'trades': trades.sum(axis=1),
        'exposure': held.abs().sum(axis=1),
    })
    return frame.where(started)


def lagged(weights, lag):
    return weights.shift(lag) if lag else weights


# ---------------------------------------------------------------- rules

def wilder_rsi(close, n):
    change = close.diff()
    up = change.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-change.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / down)


def ibs_weights(bars, calendar, symbols=IBS_ETFS):
    columns = {}
    for symbol in symbols:
        b = bars[symbol].reindex(calendar)
        span = b.high - b.low
        ibs = (b.close - b.low) / span.where(span > 0)
        columns[symbol] = (ibs < 0.2).astype(float).where(b.close.notna()) / len(symbols)
    return pd.DataFrame(columns)


def rsi2_weights(adj):
    """Connors RSI(2): enter below RSI 10 above the 200-day average, exit above the 5-day average."""
    trend, exit_line, rsi = adj.rolling(200).mean(), adj.rolling(5).mean(), wilder_rsi(adj, 2)
    out, position = np.full(len(adj), np.nan), 0.0
    for i, (price, slow, fast, r) in enumerate(zip(adj, trend, exit_line, rsi, strict=True)):
        if np.isnan(slow):
            continue
        if position and price > fast:
            position = 0.0
        elif not position and price > slow and r < 10:
            position = 1.0
        out[i] = position
    return pd.Series(out, index=adj.index)


def tom_weights(calendar):
    """Hold from the close of a month's second-to-last session to the close of the next month's third."""
    session = calendar.to_series()
    month = calendar.to_period('M')
    from_start = session.groupby(month).cumcount() + 1
    from_end = session.groupby(month).cumcount(ascending=False) + 1
    # The data's first and last months may be partial: their opening or closing sessions are unknown.
    opened, closed = month > month[0], month < month[-1]
    return ((opened & (from_start <= 2)) | (closed & (from_end <= 2))).astype(float)


def vrp_weights(vix, vix3m, available):
    """Hold SVXY on the session after a VIX close below VIX3M."""
    signal = (vix < vix3m).astype(float).where(vix.notna() & vix3m.notna())
    return signal.shift(1).where(available)


def tsmom_weights(adj, calendar):
    returns = adj.pct_change(fill_method=None)
    sign = np.sign(adj / adj.shift(DAYS) - 1)
    vol = returns.ewm(com=60, min_periods=60).std() * np.sqrt(DAYS)
    raw = sign * 0.40 / vol
    count = raw.notna().sum(axis=1)
    month = calendar.to_period('M')
    month_end = pd.Series(calendar, index=calendar).groupby(month).transform('max').eq(calendar)
    month_end &= month < month[-1]
    rebalance = month_end & count.gt(0)
    targets = raw.loc[rebalance].div(count[rebalance], axis=0).fillna(0)
    return targets.reindex(calendar).ffill()


def btc_sessions(btc, irx, calendar, lag=0, always=False):
    """Bitcoin above its 50-day average, booked on calendar days and compounded onto US sessions."""
    adj = btc.adj_close
    days = adj.index
    rf = (irx.reindex(days, method='ffill') / 100 / 365).fillna(0)
    sma = adj.rolling(50).mean()
    weights = pd.Series(1.0, index=days) if always else lagged((adj > sma).astype(float).where(sma.notna()), lag)
    book = weighted(weights.to_frame('BTC'), adj.pct_change(fill_method=None).to_frame('BTC'), rf, BTC_BP)
    book = book.loc[book.gross.notna()]
    position = calendar.searchsorted(book.index, side='left')
    keep = position < len(calendar)
    book, session = book.loc[keep], calendar[position[keep]]
    grouped = book.groupby(session)
    return pd.DataFrame({
        'gross': grouped.gross.apply(lambda x: (1 + x).prod() - 1),
        'cost': grouped.cost.sum(), 'trades': grouped.trades.sum(), 'exposure': grouped.exposure.mean(),
    }).reindex(calendar)


def reversal_book(prices, members, no_trade, calendar, lag=0):
    """Weekly S&P 500 reversal: long the 5-session losers decile, short the winners decile."""
    keys = ['date', 'ticker']
    trade = prices.set_index(keys)
    observed = (trade.adj_close.gt(0) & np.isfinite(trade.adj_close)
                & trade.volume.gt(0) & np.isfinite(trade.volume)
                & ~trade.index.isin(pd.MultiIndex.from_frame(no_trade[keys])))
    close = trade.loc[observed, 'adj_close'].unstack('ticker').reindex(calendar)
    valid = close.notna()
    formation = (close / close.shift(5) - 1).where(valid.rolling(6).sum().eq(6))
    week = calendar.to_period('W-FRI')
    decisions = pd.Series(calendar, index=calendar).groupby(week).max()
    decisions = decisions.iloc[:-1]  # the final week is not over yet
    rosters = members.groupby('date').ticker.agg(tuple)
    rows, coverage = {}, []
    for day in decisions:
        roster_date = rosters.index.asof(day)
        if pd.isna(roster_date):
            continue
        roster = list(rosters.loc[roster_date])
        score = formation.loc[day].reindex(roster).dropna()
        coverage.append(len(score) / len(roster))
        k = len(score) // 10
        if k == 0:
            continue
        ranked = score.rename('score').rename_axis('ticker').reset_index().sort_values(['score', 'ticker'])
        row = pd.Series(0.0, index=close.columns)
        row[ranked.ticker.iloc[:k].to_numpy()] = 0.5 / k
        row[ranked.ticker.iloc[-k:].to_numpy()] = -0.5 / k
        rows[day] = row
    weights = lagged(pd.DataFrame(rows).T.reindex(calendar).ffill(), lag)
    returns = close.ffill().pct_change(fill_method=None)  # 0 after a name's last close
    # Equal dollar legs: the T-bill cancels out of the long-short excess return.
    book = weighted(weights, returns, pd.Series(0.0, index=calendar), STOCK_BP)
    held = weights.fillna(0).shift(1, fill_value=0).ne(0)
    audit = {
        'missing_position_share': int((held & ~valid).to_numpy().sum()) / max(int(held.to_numpy().sum()), 1),
        'mean_priced_roster_share': float(np.mean(coverage)),
        'weeks': len(rows),
    }
    return book, audit


# ---------------------------------------------------------------- statistics

def sharpe(x):
    x = np.asarray(x, dtype=float)
    spread = x.std(ddof=1)
    return x.mean() / spread * np.sqrt(DAYS) if spread > 0 else np.nan  # NaN for a year spent flat


def bootstrap_draws(x, draws=2000, block=21, seed=41):
    """Annualized Sharpe ratios of circular block-bootstrap resamples; a 2-D input's columns move together."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, n, size=(draws, -(-n // block)))
    index = (starts[:, :, None] + np.arange(block)).reshape(draws, -1)[:, :n] % n
    sample = x[index]
    return sample.mean(axis=1) / sample.std(axis=1, ddof=1) * np.sqrt(DAYS)


def bootstrap_sharpe(x, draws=2000, block=21, seed=41):
    """95% interval of the annualized Sharpe from circular block-bootstrap resamples."""
    return tuple(np.percentile(bootstrap_draws(x, draws, block, seed), [2.5, 97.5]))


def deflated_sharpe(sr, trial_variance, trials, n, skewness, kurt):
    """Bailey and López de Prado (2014): per-period Sharpe, trial variance and Pearson kurtosis."""
    gamma = 0.5772156649
    sr0 = np.sqrt(trial_variance) * ((1 - gamma) * norm.ppf(1 - 1 / trials)
                                     + gamma * norm.ppf(1 - 1 / (trials * np.e)))
    return float(norm.cdf((sr - sr0) * np.sqrt(n - 1)
                          / np.sqrt(1 - skewness * sr + (kurt - 1) / 4 * sr ** 2)))


def summarize(book, multiple=1.0):
    book = book.dropna(subset=['gross'])
    net = book.gross - multiple * book.cost
    wealth = (1 + net).cumprod()
    return {
        'start': book.index[0].date().isoformat(), 'end': book.index[-1].date().isoformat(),
        'sessions': len(book), 'sharpe': sharpe(net),
        'excess_return': net.mean() * DAYS, 'volatility': net.std(ddof=1) * np.sqrt(DAYS),
        'max_drawdown': float(1 - (wealth / wealth.cummax()).min()),
        'exposure': book.exposure.mean(), 'turnover': book.trades.mean() * DAYS,
        'breakeven_cost_multiple': (book.gross.mean() / book.cost.mean()) if book.cost.mean() > 0 else np.inf,
    }


def split(book):
    development = book.loc[(book.index >= FIRST) & (book.index < HOLDOUT)]
    return {'development': development, 'holdout': book.loc[book.index >= HOLDOUT]}


# ---------------------------------------------------------------- study

def t_bill(irx, calendar):
    return (irx.reindex(calendar).ffill() / 100 / DAYS).fillna(0)


def books(bars, archive, lag):
    """Every candidate's daily book on the SPY session calendar."""
    spy = bars['SPY']
    calendar = pd.DatetimeIndex(spy.index)
    irx = bars['^IRX'].close
    rf = t_bill(irx, calendar)
    adj = pd.DataFrame({s: bars[s].adj_close.reindex(calendar) for s in SYMBOLS if not s.startswith(('^', 'BTC'))})
    returns = adj.pct_change(fill_method=None)
    out = {}

    overnight = adj.SPY.shift(1)
    adj_open = spy.open * spy.adj_close / spy.close
    out['overnight_spy'] = pd.DataFrame({
        'gross': adj_open / overnight - 1 - rf, 'cost': 2 * 2 * ETF_BP / 1e4, 'trades': 2.0, 'exposure': 1.0,
    }).where(overnight.notna())

    out['ibs_etf'] = weighted(lagged(ibs_weights(bars, calendar), lag), returns[list(IBS_ETFS)], rf, ETF_BP)
    out['rsi2_spy'] = weighted(lagged(rsi2_weights(adj.SPY), lag).to_frame('SPY'), returns[['SPY']], rf, ETF_BP)
    out['tom_spy'] = weighted(lagged(tom_weights(calendar), lag).to_frame('SPY'), returns[['SPY']], rf, ETF_BP)
    vix = bars['^VIX'].close.reindex(calendar)
    vix3m = bars['^VIX3M'].close.reindex(calendar)
    vrp = lagged(vrp_weights(vix, vix3m, adj.SVXY.notna() & adj.SVXY.shift(1).notna()), lag)
    out['vrp_svxy'] = weighted(vrp.to_frame('SVXY'), returns[['SVXY']], rf, SVXY_BP)
    out['tsmom_etf'] = weighted(lagged(tsmom_weights(adj[list(TSMOM_ETFS)], calendar), lag),
                                returns[list(TSMOM_ETFS)], rf, ETF_BP)
    out['btc_trend'] = btc_sessions(bars['BTC-USD'], irx, calendar, lag)
    prices, members, no_trade = archive
    reversal, audit = reversal_book(prices, members, no_trade, calendar[calendar <= ARCHIVE_END], lag)
    out['reversal_sp500'] = reversal.reindex(calendar)
    return {name: book.loc[book.index >= FIRST] for name, book in out.items()}, audit


def benchmarks(bars):
    """Holdout statistics of holding SPY or bitcoin throughout, for context; not trials."""
    calendar = pd.DatetimeIndex(bars['SPY'].index)
    irx = bars['^IRX'].close
    spy = weighted(pd.DataFrame({'SPY': 1.0}, index=calendar),
                   bars['SPY'].adj_close.pct_change(fill_method=None).to_frame('SPY'), t_bill(irx, calendar), ETF_BP)
    held = {'spy_buy_and_hold': spy, 'btc_buy_and_hold': btc_sessions(bars['BTC-USD'], irx, calendar, always=True)}
    return {name: summarize(split(book)['holdout']) for name, book in held.items()}


def combine(primary, lagged_books):
    """Inverse-volatility mix fixed on development data, scaled to 10% development volatility."""
    scale = {}
    for name, book in primary.items():
        development = split(book)['development'].dropna(subset=['gross'])
        if len(development) >= 2 * DAYS and sharpe(development.gross - development.cost) > 0:
            scale[name] = 1 / ((development.gross - development.cost).std(ddof=1) * np.sqrt(DAYS))

    def mix(source, weights):
        frames = [source[name].fillna(0) * w for name, w in weights.items()]
        started = pd.concat([source[name].gross.notna() for name in weights], axis=1).any(axis=1).cummax()
        return sum(frames).where(started)

    development = split(mix(primary, scale))['development'].dropna(subset=['gross'])
    level = 0.10 / ((development.gross - development.cost).std(ddof=1) * np.sqrt(DAYS))
    weights = {name: w * level for name, w in scale.items()}
    return mix(primary, weights), mix(lagged_books, weights), weights


def evaluate(primary, late):
    rows, yearly, holdout_net = [], [], {}
    for name in STRATEGIES:
        for sample, book in split(primary[name]).items():
            if book.gross.notna().sum() < 2:
                continue
            for case, frame, multiple in (('net', book, 1.0), ('gross', book, 0.0), ('cost_2x', book, 2.0),
                                          ('one_session_late', split(late[name])[sample], 1.0)):
                rows.append({'strategy': name, 'sample': sample, 'case': case, **summarize(frame, multiple)})
        book = primary[name].dropna(subset=['gross'])
        net = book.gross - book.cost
        holdout_net[name] = net.loc[net.index >= HOLDOUT]
        for year, values in net.groupby(net.index.year):
            yearly.append({'strategy': name, 'year': year, 'sharpe': sharpe(values),
                           'excess_return': (1 + values).prod() - 1, 'sessions': len(values)})
    metrics = pd.DataFrame(rows)
    per_period = {name: x.mean() / x.std(ddof=1) for name, x in holdout_net.items()}
    trial_variance = np.var(list(per_period.values()), ddof=1)
    gates = {}
    for name, x in holdout_net.items():
        low, high = bootstrap_sharpe(x.to_numpy())
        late_sharpe = metrics.query("strategy == @name and sample == 'holdout' and case == 'one_session_late'")
        gate = {
            'sharpe': sharpe(x), 'interval_95': [low, high],
            'deflated_sharpe': deflated_sharpe(per_period[name], trial_variance, TRIALS, len(x),
                                               skew(x), kurtosis(x, fisher=False)),
            'late_sharpe': float(late_sharpe.sharpe.iloc[0]),
        }
        gate['passes'] = bool(gate['sharpe'] >= 2 and low > 1 and gate['deflated_sharpe'] > 0.95
                              and gate['late_sharpe'] > 0)
        gates[name] = gate
    correlation = pd.DataFrame(holdout_net).corr()
    return metrics, pd.DataFrame(yearly), gates, correlation, hindsight(holdout_net)


def hindsight(holdout_net):
    """Descriptive ceiling: the best Sharpe any fixed mix of the sleeves had, picked on the holdout itself."""
    sleeves = pd.DataFrame({k: v for k, v in holdout_net.items() if k != 'combo'}).fillna(0)
    mean, cov = sleeves.mean().to_numpy(), sleeves.cov().to_numpy()

    def ratio(w):
        return w @ mean / np.sqrt(w @ cov @ w) * np.sqrt(DAYS)

    n = len(mean)
    best = minimize(lambda w: -ratio(w), np.full(n, 1 / n), bounds=[(0, None)] * n,
                    constraints=[{'type': 'eq', 'fun': lambda w: w.sum() - 1}])
    return {
        'long_only_sharpe': ratio(best.x),
        'long_only_weights': dict(zip(sleeves.columns, np.round(best.x, 3))),
        'long_short_sharpe': ratio(np.linalg.solve(cov, mean)),
    }


def figure(primary, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    for name in STRATEGIES:
        book = primary[name].loc[primary[name].index >= HOLDOUT].dropna(subset=['gross'])
        wealth = (1 + book.gross - book.cost).cumprod()
        ax.plot(wealth.index, wealth, label=name, linewidth=2.4 if name == 'combo' else 1.1,
                color='black' if name == 'combo' else None)
    ax.set_yscale('log')
    ax.set_ylabel('Growth of $1 in net excess return (log scale)')
    ax.grid(alpha=0.3)
    ax.legend(ncol=3, fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--archive', type=Path, required=True, help='directory with the S&P 500 archive files')
    parser.add_argument('--raw', type=Path, default=Path('data/sharpe-scan/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/sharpe-scan/run'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo inputs first')
    args = parser.parse_args()

    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        for symbol in SYMBOLS:
            fetch(symbol).to_csv(raw_path(args.raw, symbol), index=False)
    bars = load_yahoo(args.raw)
    archive = load_archive(args.archive)
    primary, audit = books(bars, archive, lag=0)
    late, _ = books(bars, archive, lag=1)
    late['overnight_spy'] = primary['overnight_spy']  # trades at the close and next open by construction
    primary['combo'], late['combo'], combo_weights = combine(primary, late)
    metrics, yearly, gates, correlation, ceiling = evaluate(primary, late)

    args.output.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(args.output / 'metrics.csv', index=False, float_format='%.6g')
    yearly.to_csv(args.output / 'yearly.csv', index=False, float_format='%.6g')
    pd.DataFrame({name: book.gross - book.cost for name, book in primary.items()}).to_csv(
        args.output / 'daily_net.csv', float_format='%.8g')
    figure(primary, args.output / 'holdout.png')
    summary = {
        'protocol': 'docs/sharpe-scan-protocol.md',
        'inputs': {symbol: {'file': raw_path(args.raw, symbol).name,
                            'sha256': file_digest(raw_path(args.raw, symbol)),
                            'first': bars[symbol].index[0].date().isoformat(),
                            'last': bars[symbol].index[-1].date().isoformat()} for symbol in SYMBOLS},
        'archive_sha256': ARCHIVE_HASHES,
        'reversal_audit': audit,
        'combo_weights': combo_weights,
        'gates': gates,
        'holdout_correlation': correlation.round(3).to_dict(),
        'hindsight_ceiling': ceiling,
        'benchmarks': benchmarks(bars),
    }
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=2, default=float) + '\n')
    view = metrics.query("case == 'net'").set_index(['strategy', 'sample'])[['sharpe', 'excess_return', 'volatility',
                                                                            'max_drawdown', 'exposure']]
    print(view.to_string(float_format=lambda x: f'{x:,.3f}'))
    print(json.dumps(gates, indent=1, default=float))


if __name__ == '__main__':
    main()
