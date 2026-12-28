"""Weekly LightGBM ranking of point-in-time S&P 500 members (docs/multi-indicator-ranking-protocol.md).

Every feature, sample, cost and test is fixed by the protocol. The development stage reads no price
after 2014, picks one model setting per feature set and freezes it; the holdout stage runs once.

    python -m experiments.multi_indicator_ranking.study development --archive DIR --fetch
    python -m experiments.multi_indicator_ranking.study holdout --archive DIR
"""

import argparse
import json
from dataclasses import dataclass
from datetime import date
from itertools import product
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from backtest.engine import run
from experiments.factor_tilts.study import book, describe, execution, forced_exits, relative, spy_returns
from experiments.market_state.daily import file_digest
from experiments.new_strategies.study import holm
from experiments.sharpe_scan.study import fetch, load_yahoo, raw_path, t_bill, wilder_rsi

PROTOCOL = 'docs/multi-indicator-ranking-protocol.md'
HASHES = {'prices.parquet': 'd078a56d7b1c36ebe5119023adc65dbce778eabf29304529607d8be417e6b395',
          'members.parquet': 'd36206ec1565084529e4fd49021bdde403766699ad937d33746877a149975c10'}
SYMBOLS = ('^GSPC', '^VIX', '^VIX3M', '^IRX', '^TNX', 'HYG', 'IEF')
LOAD_START, END = pd.Timestamp('1988-01-01'), pd.Timestamp('2026-11-30')
DEV_END = pd.Timestamp('2014-12-31')
TRAIN_START = 1990
YEARS = {'development': range(2000, 2015), 'holdout': range(2015, 2027)}
MIN_PRICED = 100                                  # archive stocks with a close that make a date a session
HISTORY, HISTORY_WINDOW = 253, 260                # valid closes a stock needs, in this many sessions
MARKET_STALE = 5                                  # sessions a market series may be carried forward
STALE_VOLUME, STALE_ROWS = 0.01, 20               # an unchanged close below this share of median volume is no trade
RESUME = 60                                       # sessions to wait for a halted stock's next close

TD9_RSI = ['td_day', 'td_week', 'buy9_day', 'sell9_day', 'buy9_week', 'sell9_week', 'rsi2', 'rsi14']
TREND_RISK = ['above_200d', 'mom_252_21', 'ret_252', 'drawdown_252', 'vol_20', 'vol_ratio']
MARKET = ['vix', 'vix_term', 'variance_premium', 'credit', 'term_spread', 'breadth_20d', 'breadth_buy9',
          'breadth_sell9']
SETS = {'td9rsi': TD9_RSI, 'ticker': TD9_RSI + TREND_RISK, 'full': TD9_RSI + TREND_RISK + MARKET}
ARMS = ('mom', *SETS)
LEAVES, TREES, MIN_ROWS = (4, 8, 16), (50, 150, 400), (500, 5000)
SEEDS = range(5)
BASE = {'objective': 'regression', 'learning_rate': 0.05, 'bagging_fraction': 0.5, 'bagging_freq': 1,
        'feature_fraction': 0.5, 'lambda_l2': 5.0, 'deterministic': True, 'force_col_wise': True,
        'feature_pre_filter': False, 'num_threads': 6, 'verbosity': -1}

KEEP = 0.3                                        # low-turnover books hold a stock until it leaves the top 30%
COSTS_BP = (5.0, 0.0, 10.0)
WEEKS = 52
DRAWS, BLOCK, SEED = 10_000, 13, 41
SETTINGS = {'protocol': PROTOCOL, 'sets': SETS, 'grid': {'leaves': LEAVES, 'trees': TREES, 'min_rows': MIN_ROWS},
            'lightgbm': BASE, 'seeds': list(SEEDS), 'costs_bp': COSTS_BP, 'keep': KEEP, 'draws': DRAWS,
            'block': BLOCK, 'seed': SEED}


# ---------------------------------------------------------------- inputs

@dataclass
class Data:
    close: pd.DataFrame       # valid adjusted closes, sessions × every ticker that was a member
    rosters: pd.Series        # roster date -> tuple of tickers
    market: pd.DataFrame      # Yahoo closes on the sessions, before carrying
    spy: pd.Series
    rf: pd.Series


def check_archive(archive):
    for name, expected in HASHES.items():
        if file_digest(archive / name) != expected:
            raise ValueError(f'{archive / name}: SHA-256 differs from the snapshot-2026-12 release')


def traded(rows):
    """True for rows that are real trades: not carried, not zero volume, not a halted stock's flat quote."""
    rows = rows.sort_values(['ticker', 'date'])
    by_ticker = rows.groupby('ticker', sort=False)
    usual = by_ticker.volume.transform(lambda v: v.shift(1).rolling(STALE_ROWS, min_periods=1).median())
    flat = rows.adj_close.eq(by_ticker.adj_close.shift(1)) & rows.volume.lt(STALE_VOLUME * usual)
    ok = (rows.adj_close.gt(0) & np.isfinite(rows.adj_close) & rows.source.ne('carried-patch')
          & ~rows.volume.eq(0) & ~flat)
    return ok.sort_index()


def load(archive, raw, until=END):
    bars = {s: b.loc[LOAD_START:until] for s, b in load_yahoo(raw, SYMBOLS).items()}
    prices = pd.read_parquet(archive / 'prices.parquet', columns=['date', 'ticker', 'adj_close', 'volume', 'source'],
                             filters=[('date', '>=', LOAD_START), ('date', '<=', until)])
    rosters = pd.read_parquet(archive / 'members.parquet', columns=['date', 'ticker'])
    rosters = rosters.loc[rosters.date <= until].groupby('date').ticker.agg(tuple)
    names = set().union(*rosters.loc[rosters.index.asof(LOAD_START):])
    prices = prices.loc[prices.ticker.isin(names | {'SPY'})]
    prices = prices.loc[traded(prices)]
    spy = prices.loc[prices.ticker.eq('SPY')].set_index('date').adj_close
    close = prices.loc[prices.ticker.ne('SPY')].pivot(index='date', columns='ticker', values='adj_close')
    days = close.index[close.notna().sum(axis=1).ge(MIN_PRICED) & close.index.isin(bars['^GSPC'].index)]
    close = close.loc[days].sort_index(axis=1)
    market = pd.DataFrame({s: (b.adj_close if s in ('HYG', 'IEF') else b.close).reindex(days)
                           for s, b in bars.items()})
    return Data(close, rosters, market, spy.reindex(days), t_bill(market['^IRX'], days))


# ---------------------------------------------------------------- calendar and features

def weeks(days):
    """Decision, entry and exit sessions of every calendar week whose exit is on file."""
    session = pd.Series(days, index=days)
    table = session.groupby(days.to_period('W-SUN')).agg(['first', 'last'])
    out = pd.DataFrame({'decision': table['last'], 'entry': table['first'].shift(-1),
                        'exit': table['first'].shift(-2)}).dropna()
    return out.reset_index(drop=True)


def td_count(close):
    """Signed TD9 count: closes in a row above (+) or below (−) the close four bars earlier."""
    sign = np.sign(close[4:] - close[:-4])
    out = np.full(len(close), np.nan)
    run_length = 0.0
    for i, s in enumerate(sign, start=4):
        run_length = run_length + s if s and np.sign(run_length) in (0, s) else s
        out[i] = run_length
    return out


def ticker_features(close):
    """One stock's features at each of its valid closes. `close` has no missing values."""
    c = close
    daily = pd.Series(td_count(c.to_numpy()), index=c.index)
    # A week's bar is its last valid close; only the week's last session is ever read as a decision.
    week = c.index.to_period('W-SUN')
    last = ~pd.Series(week, index=c.index).duplicated(keep='last')
    weekly = pd.Series(td_count(c[last].to_numpy()), index=c.index[last]).reindex(c.index)
    vol = np.log(c / c.shift(1)).rolling(20).std()
    frame = pd.DataFrame({
        'td_day': daily, 'td_week': weekly,
        'buy9_day': daily.eq(-9).astype(float), 'sell9_day': daily.eq(9).astype(float),
        'buy9_week': weekly.eq(-9).astype(float), 'sell9_week': weekly.eq(9).astype(float),
        'rsi2': wilder_rsi(c, 2), 'rsi14': wilder_rsi(c, 14),
        'above_200d': c / c.rolling(200).mean() - 1,
        'mom_252_21': c.shift(21) / c.shift(252) - 1, 'ret_252': c / c.shift(252) - 1,
        'drawdown_252': c / c.rolling(252).max() - 1,
        'vol_20': vol, 'vol_ratio': vol / vol.rolling(252).mean(),
        'above_20d': c.gt(c.rolling(20).mean()).astype(float),
    })
    return frame


def market_features(market):
    """The same reading for every stock, from closes through each session."""
    m = market.ffill(limit=MARKET_STALE)
    returns = np.log(m['^GSPC'] / m['^GSPC'].shift(1))
    realized = 252 * 1e4 * (returns ** 2).rolling(21).mean()
    credit = m['HYG'] / m['IEF']
    return pd.DataFrame({
        'vix': m['^VIX'], 'vix_term': m['^VIX'] / m['^VIX3M'], 'variance_premium': m['^VIX'] ** 2 - realized,
        'credit': credit / credit.rolling(50).mean() - 1, 'term_spread': m['^TNX'] - m['^IRX']})


def percentile(x):
    """Average rank within the group, scaled to the open interval (−½, ½); missing stays missing."""
    return (x.rank() - 0.5) / x.count() - 0.5


def exits(close):
    """Exit price at each session, and the row by which it is known.

    The price is that session's close, else the next one within 60 sessions, else the last one, which
    is only known to be the exit once those 60 sessions have passed.
    """
    price = close.bfill(limit=RESUME).fillna(close.ffill()).to_numpy()
    position = np.arange(len(close))
    rows = close.notna().mul(position, axis=0).where(close.notna()).bfill(limit=RESUME).to_numpy()
    return price, np.where(np.isnan(rows), position[:, None] + RESUME, rows).astype(int)


def build(data):
    """One row per decision and eligible member: features, label, and the marks behind it."""
    close = data.close
    calendar = weeks(close.index)
    calendar = calendar.loc[calendar.decision.dt.year >= TRAIN_START]
    eligible_history = close.notna().rolling(HISTORY_WINDOW, min_periods=1).sum().ge(HISTORY).loc[calendar.decision]
    decisions = pd.DatetimeIndex(calendar.decision)
    rosters = {d: data.rosters.loc[data.rosters.index.asof(d)] for d in decisions}
    member = pd.DataFrame(False, index=decisions, columns=close.columns)
    for d, names in rosters.items():
        member.loc[d, close.columns.intersection(names)] = True
    eligible = member & close.loc[decisions].notna() & eligible_history

    pieces = []
    for ticker in close.columns[eligible.any()]:
        days = decisions[eligible[ticker].to_numpy()]
        frame = ticker_features(close[ticker].dropna()).loc[days]
        frame.insert(0, 'ticker', ticker)
        pieces.append(frame.rename_axis('decision').reset_index())
    panel = pd.concat(pieces, ignore_index=True).merge(calendar, on='decision')

    exit_price, known_row = exits(close)
    row, exit_row = close.index.get_indexer(panel.entry), close.index.get_indexer(panel.exit)
    column = close.columns.get_indexer(panel.ticker)
    entry_price = close.to_numpy()[row, column]
    panel['ret'] = exit_price[exit_row, column] / entry_price - 1        # NaN without a close at the entry
    after = close.index.append(pd.DatetimeIndex([pd.Timestamp.max.floor('D')]))     # not known within the data
    panel['known'] = after[np.minimum(known_row[exit_row, column], len(close))]
    panel['exit_missing'] = np.isnan(close.to_numpy()[exit_row, column]) & np.isfinite(entry_price)

    panel = panel.sort_values(['decision', 'ticker'], ignore_index=True)
    by_week = panel.groupby('decision')
    # One late exit changes every rank in its week, so a week's labels are known together.
    panel['known'] = panel.known.where(panel.ret.notna()).groupby(panel.decision).transform('max')
    breadth = pd.DataFrame({'breadth_20d': by_week.above_20d.mean(), 'breadth_buy9': by_week.buy9_day.mean(),
                            'breadth_sell9': by_week.sell9_day.mean()})
    context = market_features(data.market).loc[breadth.index].join(breadth)
    panel = panel.drop(columns='above_20d').join(context, on='decision')
    for name in TREND_RISK:
        panel[name] = by_week[name].transform(percentile)
    panel['label'] = by_week.ret.transform(percentile)
    panel['mom'] = panel.mom_252_21.fillna(0.0)           # the median rank
    coverage = pd.DataFrame({'roster': pd.Series({d: len(set(n)) for d, n in rosters.items()}),
                             'members_priced': member.sum(axis=1)})
    return panel, coverage


# ---------------------------------------------------------------- models

def fold(panel, year):
    """Training rows whose outcome was known by the session before `year`'s first decision, and the test rows."""
    test = panel.decision.dt.year.eq(year)
    first = panel.decision[test].min()
    train = (panel.known < first) & panel.label.notna()
    return train.to_numpy(), test.to_numpy()


def fit(dataset, leaves, trees, min_rows, seed):
    params = BASE | {'num_leaves': leaves, 'min_data_in_leaf': min_rows, 'seed': seed}
    return lgb.train(params, dataset, num_boost_round=trees)


def training_set(panel, train, features):
    data = lgb.Dataset(panel.loc[train, features].to_numpy(np.float32), panel.label[train].to_numpy(),
                       feature_name=list(features), params=BASE, free_raw_data=False)
    return data.construct()


def weekly_ic(panel, score):
    """Spearman correlation of a score with the label within each week."""
    frame = pd.DataFrame({'decision': panel.decision, 'score': score, 'label': panel.label})
    frame = frame.loc[frame.score.notna() & frame.label.notna()]
    week = frame.decision
    ranks = frame[['score', 'label']].groupby(week).rank()
    ranks -= ranks.groupby(week).transform('mean')
    sums = pd.DataFrame({'xy': ranks.score * ranks.label, 'xx': ranks.score ** 2, 'yy': ranks.label ** 2}
                        ).groupby(week).sum()
    return (sums.xy / np.sqrt(sums.xx * sums.yy).replace(0, np.nan)).fillna(0.0)


def search(panel, years):
    """Development grid: mean weekly IC of every setting and feature set, one seed."""
    rows = []
    scores = {}
    for year in years:
        train, test = fold(panel, year)
        for name, features in SETS.items():
            data = training_set(panel, train, features)
            x = panel.loc[test, features].to_numpy(np.float32)
            for leaves, min_rows in product(LEAVES, MIN_ROWS):
                # Boosting is sequential, so one long run holds every shorter one.
                model = fit(data, leaves, max(TREES), min_rows, seed=0)
                for trees in TREES:
                    out = scores.setdefault((name, leaves, trees, min_rows), np.full(len(panel), np.nan))
                    out[test] = model.predict(x, num_iteration=trees)
        print(f'grid {year}', flush=True)
    for (name, leaves, trees, min_rows), score in scores.items():
        ic = weekly_ic(panel, score)
        rows.append({'set': name, 'leaves': leaves, 'trees': trees, 'min_rows': min_rows, 'weeks': len(ic),
                     'mean_ic': ic.mean(), 'ic_std': ic.std(ddof=1)})
    return pd.DataFrame(rows)


def choose(grid):
    """The setting with the best mean IC per feature set; ties go to the earlier, smaller model."""
    best = grid.loc[grid.groupby('set', sort=False).mean_ic.idxmax()]
    return {r.set: {'leaves': int(r.leaves), 'trees': int(r.trees), 'min_rows': int(r.min_rows),
                    'grid_ic': float(r.mean_ic)} for r in best.itertuples()}


def predict(panel, years, chosen):
    """Seed-averaged within-week score ranks of every model arm, and split gain by feature."""
    scores = {name: np.zeros(len(panel)) for name in SETS}
    tested = np.zeros(len(panel), bool)
    gains = []
    for year in years:
        train, test = fold(panel, year)
        tested |= test
        week = panel.decision[test]
        for name, features in SETS.items():
            data = training_set(panel, train, features)
            x = panel.loc[test, features].to_numpy(np.float32)
            setting = chosen[name]
            for seed in SEEDS:
                model = fit(data, setting['leaves'], setting['trees'], setting['min_rows'], seed)
                raw = pd.Series(model.predict(x), index=week.index)
                scores[name][test] += raw.groupby(week).transform(percentile).to_numpy() / len(SEEDS)
                gain = model.feature_importance('gain')
                gains += [{'arm': name, 'year': year, 'seed': seed, 'feature': f, 'gain': g / max(gain.sum(), 1e-12)}
                          for f, g in zip(features, gain)]
        print(f'predict {year}', flush=True)
    out = panel.loc[tested, ['decision', 'entry', 'exit', 'ticker', 'ret', 'label', 'exit_missing', 'mom']]
    out = out.rename(columns={'ticker': 'symbol'})        # `ticker` is an arm
    for name in SETS:
        out[name] = scores[name][tested]
    importance = pd.DataFrame(gains).groupby(['arm', 'feature'], sort=False).gain.mean().reset_index()
    return out.reset_index(drop=True), importance


# ---------------------------------------------------------------- books

def rank_table(scores, arm, columns):
    """Position of every eligible stock in its week, best first from 1; ties go to the first ticker."""
    table = scores.pivot(index='decision', columns='symbol', values=arm).reindex(columns=columns)
    return table.rank(axis=1, ascending=False, method='first')


def picks(ranks, slow=False):
    """True for the stocks each decision holds: the top tenth, or held ones until they leave the top 30%."""
    count = ranks.notna().sum(axis=1)
    size = np.ceil(count / 10).astype(int)
    if not slow:
        return ranks.le(size, axis=0)
    order = ranks.to_numpy()
    out = np.zeros(order.shape, bool)
    held = np.zeros(order.shape[1], bool)
    for i in range(len(order)):
        k, limit = size.iloc[i], np.ceil(KEEP * count.iloc[i])
        stay = held & (order[i] <= limit)
        if stay.sum() > k:                                # fewer places than last week: keep the best
            stay &= order[i] <= np.sort(order[i][stay])[k - 1]
        free = np.where(stay | np.isnan(order[i]), np.inf, order[i])
        add = np.argsort(free, kind='stable')[:k - stay.sum()]
        held = stay
        held[add] = True
        out[i] = held
    return pd.DataFrame(out, index=ranks.index, columns=ranks.columns)


def target(selected):
    chosen = selected.astype(float)
    return chosen.div(chosen.sum(axis=1), axis=0)


def books(scores, columns):
    """Target weights by book name, dated at the decisions."""
    out = {'ew': target(rank_table(scores, 'mom', columns).notna())}
    for arm in ARMS:
        ranks = rank_table(scores, arm, columns)
        out[arm] = target(picks(ranks))
        out[f'{arm}_slow'] = target(picks(ranks, slow=True))
    return out


def replay(panel, weights, start, end, cost_bp, late=0):
    """The engine fills a decision at the next session's close, or one session later still."""
    if late:
        days = panel.days
        weights = weights.set_axis(days[days.get_indexer(weights.index) + late])
    return run(panel, weights, execution(cost_bp), start=start, end=end)


# ---------------------------------------------------------------- statistics

def draws(n, seed=SEED):
    starts = np.random.default_rng(seed).integers(0, n, size=(DRAWS, -(-n // BLOCK)))
    return ((starts[:, :, None] + np.arange(BLOCK)).reshape(DRAWS, -1)[:, :n]) % n


def test_mean(x, ratio=False):
    """Mean of a weekly series, or its annualized mean ÷ standard deviation, with interval and one-sided p."""
    x = np.asarray(x, float)

    def statistic(sample):
        mean = sample.mean(axis=-1)
        return mean / sample.std(axis=-1, ddof=1) * np.sqrt(WEEKS) if ratio else mean

    resampled = statistic(x[draws(len(x))])
    low, high = np.percentile(resampled, [2.5, 97.5])
    return {'value': float(statistic(x)), 'low': float(low), 'high': float(high),
            'p': float((resampled <= 0).mean()), 'weeks': len(x)}


def weekly_active(equity, benchmark, marks):
    """Difference of two accounts' returns between consecutive weekly trade closes."""
    a, b = equity.reindex(marks), benchmark.reindex(marks)
    return (a / a.shift(1) - b / b.shift(1)).dropna()


def evaluate(data, scores, sample):
    columns = data.close.columns[data.close.columns.isin(scores.symbol)]
    panel = book(data.close[columns])
    weights = books(scores, columns)
    trade_days = pd.DatetimeIndex(scores.entry.unique()).union(scores.exit.unique())
    ic = pd.DataFrame({arm: weekly_ic(scores, scores[arm]) for arm in ARMS})

    rows, equity, active, daily = [], {}, {}, {}
    for cost, late in [(c, 0) for c in COSTS_BP] + [(COSTS_BP[0], 1)]:
        at = panel.days.get_indexer(trade_days) + late            # a late book is measured between its own trades
        marks = panel.days[at[at < len(panel.days)]]
        for name, w in weights.items():
            result = replay(panel, w, marks[0], marks[-1], cost, late)
            r = result.returns
            rf = data.rf.reindex(r.index)
            equity[name] = result.equity
            row = {'sample': sample, 'book': name, 'cost_bp': cost, 'late': late}
            row |= describe(r, rf, result.equity, result.turnover, (result.shares != 0).sum(axis=1))
            if name == 'ew':
                spy, ew = spy_returns(data.spy, r.index), r
                if cost == COSTS_BP[0] and not late:
                    rows.append({'sample': sample, 'book': 'spy'} | describe(spy, rf))
                    daily['spy'] = spy
            else:
                row |= relative(r, ew, rf, 'ew', intervals=False)
                difference = weekly_active(equity[name], equity['ew'], marks)
                test = test_mean(difference, ratio=True)
                row |= {'ir': test['value'], 'ir_low': test['low'], 'ir_high': test['high'], 'ir_p': test['p']}
                active[(name, cost, late)] = difference
            row |= relative(r, spy, rf, 'spy', intervals=False)
            if cost == COSTS_BP[0] and not late:
                row['forced_exits'], row['delisting_bound'] = forced_exits(result, panel)
                daily[name] = r
            rows.append(row)
    return pd.DataFrame(rows), ic, active, pd.DataFrame(daily)


def tests(ic, metrics):
    base = metrics.loc[metrics.book.eq('full')].set_index(['cost_bp', 'late'])
    main = base.loc[(5.0, 0)]
    out = {'H1': test_mean(ic.full - ic.td9rsi), 'H2': test_mean(ic.full - ic.ticker),
           'H3': {'value': main.ir, 'low': main.ir_low, 'high': main.ir_high, 'p': main.ir_p,
                  'at_10bp': base.loc[(10.0, 0)].ir, 'one_session_late': base.loc[(5.0, 1)].ir}}
    adjusted = holm({k: v['p'] for k, v in out.items()})
    for name in out:
        out[name]['holm_p'] = adjusted[name]
    verdicts = {'indicators_help_rank': adjusted['H1'] < 0.05, 'market_context_helps': adjusted['H2'] < 0.05,
                'tradable': adjusted['H3'] < 0.05 and out['H3']['at_10bp'] > 0 and out['H3']['one_session_late'] > 0}
    return out, {k: bool(v) for k, v in verdicts.items()}


def ic_table(ic, sample):
    series = {arm: ic[arm] for arm in ARMS} | {
        'full − td9rsi': ic.full - ic.td9rsi, 'full − ticker': ic.full - ic.ticker,
        'ticker − td9rsi': ic.ticker - ic.td9rsi, 'full − mom': ic.full - ic.mom}
    return pd.DataFrame([{'sample': sample, 'series': k} | test_mean(v) | {'std': v.std(ddof=1),
                         'positive_weeks': (v > 0).mean()} for k, v in series.items()])


def deciles(scores, sample):
    """Mean label, and mean weekly return over the eligible average, by decile of each arm's score (10 is best)."""
    rows = []
    excess = scores.ret - scores.groupby('decision').ret.transform('mean')
    for arm in ARMS:
        place = scores.groupby('decision')[arm].rank(method='first', pct=True)
        decile = np.ceil(place * 10).clip(1, 10).astype(int)
        weekly = pd.DataFrame({'label': scores.label, 'excess': excess}).groupby([scores.decision, decile]).mean()
        rows += [{'sample': sample, 'arm': arm, 'decile': int(d), 'mean_label': v.label, 'excess_bp': v.excess * 1e4}
                 for d, v in weekly.groupby(level=1).mean().iterrows()]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- figure

def figure(ic_tables, daily, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import matplotlib.ticker
    names = {'mom': '12–1 momentum', 'td9rsi': 'TD9 + RSI', 'ticker': '+ trend and risk', 'full': '+ market context'}
    colors = {'mom': 'tab:gray', 'td9rsi': 'tab:orange', 'ticker': 'tab:blue', 'full': 'tab:red'}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    ax = axes[0]
    for offset, (sample, marker) in enumerate((('development', 'o'), ('holdout', 's'))):
        table = ic_tables.loc[ic_tables['sample'].eq(sample)].set_index('series').loc[list(ARMS)]
        x = np.arange(len(ARMS)) + (offset - 0.5) * 0.25
        ax.errorbar(x, table.value, [table.value - table.low, table.high - table.value], fmt=marker, capsize=3,
                    color='tab:blue' if offset else 'tab:gray', label=f'{sample.capitalize()}')
    ax.axhline(0, color='black', lw=0.8)
    ax.set_xticks(np.arange(len(ARMS)), [names[a] for a in ARMS])
    ax.set_title('Mean weekly rank correlation with 95% interval', fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    ax.grid(alpha=0.3, axis='y')
    ax = axes[1]
    for name in ARMS:
        curve = (1 + daily[name]).cumprod() / (1 + daily['ew']).cumprod()
        ax.plot(curve.index, curve, color=colors[name], lw=1.3, label=names[name])
    ax.axhline(1, color='black', lw=1.2, label='All eligible members')
    ax.set_yscale('log')
    ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(7))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FormatStrFormatter('%.2f'))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_title('Top-tenth book ÷ all eligible members, 2015–2026, after 5 bp a side', fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------- command line

def write(frame, path):
    frame.to_csv(path, index=False, float_format='%.6g')


def cover(panel, coverage, years):
    rows = panel.loc[panel.decision.dt.year.isin(years)]
    year = rows.decision.dt.year
    out = pd.DataFrame({'weeks': rows.groupby(year).decision.nunique(), 'stock_weeks': rows.groupby(year).size(),
                        'no_entry_close': rows.ret.isna().groupby(year).sum(),
                        'exit_at_other_close': rows.exit_missing.groupby(year).sum()})
    roster = coverage.roster.groupby(coverage.index.year).sum()
    out['eligible_share'] = out.stock_weeks / roster.reindex(out.index)
    return out.rename_axis('year').reset_index()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('stage', choices=('development', 'holdout'))
    parser.add_argument('--archive', type=Path, required=True, help='directory with the snapshot-2026-12 files')
    parser.add_argument('--raw', type=Path, default=Path('data/multi-indicator-ranking/raw'))
    parser.add_argument('--output', type=Path, default=Path('data/multi-indicator-ranking'))
    parser.add_argument('--fetch', action='store_true', help='download and freeze the Yahoo series first')
    args = parser.parse_args()
    check_archive(args.archive)
    if args.fetch:
        args.raw.mkdir(parents=True, exist_ok=True)
        for symbol in SYMBOLS:
            fetch(symbol, start=date(1988, 1, 1), end=END.date()).to_csv(raw_path(args.raw, symbol), index=False)
    out, frozen_path = args.output, args.output / 'frozen.json'
    out.mkdir(parents=True, exist_ok=True)
    inputs = HASHES | {raw_path(args.raw, s).name: file_digest(raw_path(args.raw, s)) for s in SYMBOLS}
    settings = json.loads(json.dumps(SETTINGS))

    if args.stage == 'development':
        if frozen_path.exists():
            raise FileExistsError(f'{frozen_path}: the development stage already ran; it runs once')
        data = load(args.archive, args.raw, until=DEV_END)
        panel, coverage = build(data)
        grid = search(panel, YEARS['development'])
        chosen = choose(grid)
        write(grid, out / 'grid.csv')
    else:
        if not frozen_path.exists():
            raise FileNotFoundError(f'{frozen_path}: run the development stage first')
        if (out / 'holdout_metrics.csv').exists():
            raise FileExistsError('the holdout stage already ran; it runs once')
        record = json.loads(frozen_path.read_text())
        if record['settings'] != settings or record['inputs'] != inputs:
            raise ValueError('the settings or inputs changed since the development stage')
        chosen = record['chosen']
        data = load(args.archive, args.raw)
        panel, coverage = build(data)

    sample = args.stage
    scores, importance = predict(panel, YEARS[sample], chosen)
    scores.to_parquet(out / f'{sample}_scores.parquet')
    metrics, ic, active, daily = evaluate(data, scores, sample)
    write(metrics, out / f'{sample}_metrics.csv')
    ic.rename_axis('decision').to_csv(out / f'{sample}_ic.csv', float_format='%.6g')
    write(ic_table(ic, sample), out / f'{sample}_ic_summary.csv')
    write(deciles(scores, sample), out / f'{sample}_deciles.csv')
    write(importance, out / f'{sample}_importance.csv')
    write(cover(panel, coverage, YEARS[sample]), out / f'{sample}_coverage.csv')
    daily.rename_axis('day').to_csv(out / f'{sample}_daily.csv', float_format='%.10g')
    result, verdicts = tests(ic, metrics)

    if sample == 'development':
        frozen_path.write_text(json.dumps({'settings': settings, 'inputs': inputs, 'chosen': chosen,
                                           'development_tests': result}, indent=2) + '\n')
    else:
        both = pd.concat([pd.read_csv(out / f'{s}_ic_summary.csv') for s in YEARS])
        write(both, out / 'ic_summary.csv')
        weekly = pd.concat([pd.read_csv(out / f'{s}_ic.csv', parse_dates=['decision'], index_col='decision')
                            for s in YEARS])
        yearly = weekly.groupby(weekly.index.year).mean().rename_axis('year').reset_index()
        write(yearly, out / 'ic_yearly.csv')
        figure(both, daily, out / 'ranking.png')
        (out / 'summary.json').write_text(json.dumps(
            {'protocol': PROTOCOL, 'inputs': inputs, 'settings': settings, 'chosen': chosen,
             'first_decision': str(scores.decision.min().date()), 'last_decision': str(scores.decision.max().date()),
             'tests': result, 'verdicts': verdicts}, indent=2, default=float) + '\n')
    print(json.dumps({'chosen': chosen, 'tests': result, 'verdicts': verdicts}, indent=1, default=float))
    view = metrics.loc[metrics.cost_bp.isna() | (metrics.cost_bp.eq(5) & metrics.late.eq(0))]
    print(view[['book', 'cagr', 'volatility', 'sharpe', 'max_drawdown', 'turnover', 'ir', 'ir_low', 'ir_high']]
          .to_string(index=False, float_format=lambda x: f'{x:,.3f}'))


if __name__ == '__main__':
    main()
