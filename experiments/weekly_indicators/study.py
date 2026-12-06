"""Evaluate three fixed weekly ranking rules on a frozen S&P 500 archive."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.market_state.daily import file_digest

FIRST_YEAR, FINAL_YEAR = 2010, 2022
ARCHIVE_END = pd.Timestamp('2026-12-02')
ARCHIVE_HASHES = {
    'prices.parquet': '602c1c4721de3362a2fac1f7b44f0ad7b9efd813d116f30eb438e4609b469bdc',
    'members.parquet': 'dafd6ff72924270536978ebbfce32e91f1ece15e952093ed774783d622539ecc',
    'no_trade_days.csv': 'e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1',
}
ARMS = ('momentum', 'momentum_pullback', 'pullback')


def weekly_panel(prices, members, no_trade):
    """Return one row per decision-time member, including missing scores and outcomes."""
    keys = ['date', 'ticker']
    if prices.duplicated(keys).any() or members.duplicated(keys).any():
        raise ValueError('duplicate price or membership key')
    trade = prices.set_index(keys)
    observed = (trade.adj_close.gt(0) & np.isfinite(trade.adj_close)
                & trade.volume.gt(0) & np.isfinite(trade.volume)
                & ~trade.index.isin(pd.MultiIndex.from_frame(no_trade[keys])))
    close = trade.loc[observed, 'adj_close'].unstack('ticker')
    if 'SPY' not in close:
        raise ValueError('no observed SPY calendar')
    calendar = pd.DatetimeIndex(close['SPY'].dropna().index)
    close = close.loc[calendar]
    session = calendar.to_series()
    weeks = session.groupby(calendar.to_period('W-FRI')).agg(['first', 'last'])
    weeks['entry'] = weeks['first'].shift(-1)
    weeks['exit'] = weeks['first'].shift(-2)
    weeks = weeks.dropna()
    weeks = weeks.loc[(weeks['last'].dt.year.ge(FIRST_YEAR)) & (weeks['exit'].le(ARCHIVE_END))]
    weeks = weeks.loc[weeks['last'].dt.year.ge(FINAL_YEAR).eq(weeks['exit'].dt.year.ge(FINAL_YEAR))]
    rosters = members.groupby('date').ticker.agg(tuple)
    complete = close.rolling(253).count().eq(253)
    momentum = close.shift(21).div(close.shift(252)).sub(1).where(complete)
    pullback = (1 - close.div(close.shift(5))).where(complete)
    rows = []
    for week in weeks.itertuples():
        decision = week.last
        roster_date = rosters.index.asof(decision)
        if pd.isna(roster_date):
            raise ValueError(f'no historical roster at {decision.date()}')
        names = list(rosters.loc[roster_date])
        rows.append(pd.DataFrame({
            'decision': decision, 'entry': week.entry, 'exit': week.exit, 'roster_date': roster_date,
            'sample': 'final' if decision.year >= FINAL_YEAR else 'development', 'ticker': names,
            'momentum': momentum.loc[decision].reindex(names).to_numpy(),
            'pullback': pullback.loc[decision].reindex(names).to_numpy(),
            'forward_return': close.loc[week.exit].div(close.loc[week.entry]).sub(1).reindex(names).to_numpy(),
        }))
    return pd.concat(rows, ignore_index=True)


def _rank_ic(scores, outcomes):
    scores = scores.loc[outcomes.notna()].rank()
    actual = outcomes.dropna().rank()
    return scores.corr(actual) if scores.nunique() > 1 and actual.nunique() > 1 else np.nan


def _target_turnover(previous, current):
    common = len(previous & current)
    old_weight, new_weight = 1 / len(previous), 1 / len(current)
    return (common * abs(old_weight - new_weight) + (len(previous) - common) * old_weight
            + (len(current) - common) * new_weight)


def evaluate(panel, min_eligible=100):
    """Aggregate weekly marks without changing selections when a realized outcome is absent."""
    rows = []
    previous = {}
    prior_week = None
    for (sample, decision), week in panel.groupby(['sample', 'decision'], sort=True):
        row = {'sample': sample, 'decision': decision, 'entry': week.entry.iloc[0] if 'entry' in week else None,
               'exit': week.exit.iloc[0] if 'exit' in week else None, 'roster': len(week)}
        valid = np.isfinite(week[['momentum', 'pullback']]).all(axis=1)
        by_label = week.loc[valid].sort_values('ticker').set_index('ticker')
        candidates = by_label.sort_values('momentum', ascending=False, kind='stable')
        outcomes = candidates.forward_return.where(np.isfinite(candidates.forward_return))
        n = len(candidates)
        row.update(eligible=n, observed=int(outcomes.count()), picks=0)
        week_number = decision.to_period('W-FRI').ordinal
        if prior_week != (sample, week_number - 1):
            previous.clear()
        prior_week = sample, week_number
        if n < min_eligible:
            previous.clear()
            rows.append(row)
            continue

        k = (n + 9) // 10
        leaders = candidates.iloc[:(n + 4) // 5].sort_index()
        picks = {
            'momentum': candidates.index[:k],
            'momentum_pullback': leaders.pullback.nlargest(k).index,
            'pullback': by_label.pullback.nlargest(k).index,
        }
        row.update(picks=k, equal_weight=outcomes.mean() if outcomes.count() == n else np.nan,
                   momentum_ic=_rank_ic(candidates.momentum, outcomes),
                   pullback_ic=_rank_ic(candidates.pullback, outcomes),
                   leader_pullback_ic=_rank_ic(leaders.pullback, outcomes.loc[leaders.index]))
        loss_scenario = {}
        for arm, tickers in picks.items():
            returns = outcomes.loc[tickers]
            missing = int(returns.isna().sum())
            row[f'{arm}_missing'] = missing
            row[arm] = returns.mean() if not missing else np.nan
            loss_scenario[arm] = returns.fillna(-1).mean()
            current = set(tickers)
            row[f'{arm}_turnover'] = _target_turnover(previous[arm], current) if arm in previous else np.nan
            previous[arm] = current
        row['paired_delta'] = row['momentum_pullback'] - row['momentum']
        row['delta_loss_scenario'] = loss_scenario['momentum_pullback'] - loss_scenario['momentum']
        change = row['momentum_pullback_turnover'] - row['momentum_turnover']
        for cost in (2.5, 5):
            row[f'delta_at_{cost:g}bp_per_side'] = row['paired_delta'] - cost / 10_000 * change
        rows.append(row)
    return pd.DataFrame(rows)


def _mean(values):
    valid = values[np.isfinite(values)]
    return float(valid.mean()) if len(valid) else None


def _interval(values):
    values = values.to_numpy()
    n = len(values)
    rng = np.random.default_rng(41)
    starts = rng.integers(n, size=(4000, (n + 12) // 13, 1))
    indices = ((starts + np.arange(13)) % n).reshape(4000, -1)[:, :n]
    draws = values[indices]
    counts = np.isfinite(draws).sum(axis=1)
    observed = counts > 0
    return (np.quantile(np.nansum(draws[observed], axis=1) / counts[observed], [.025, .975]).tolist()
            if observed.any() else None)


def summarize(weekly):
    summaries = {}
    for sample, weeks in weekly.groupby('sample'):
        result = {'weeks': len(weeks), 'eligible_mean': _mean(weeks.eligible),
                  'roster_mean': _mean(weeks.roster), 'low_coverage_weeks': int(weeks.picks.eq(0).sum()),
                  'unknown_outcomes': int((weeks.eligible - weeks.observed).sum()),
                  'equal_weight': {'mean': _mean(weeks.equal_weight), 'weeks': int(weeks.equal_weight.count())}}
        paired = weeks.paired_delta.notna()
        result['paired_weeks'] = int(paired.sum())
        result['paired_means'] = {arm: _mean(weeks.loc[paired, arm]) for arm in ARMS[:2]}
        result['paired_delta'] = {'mean': _mean(weeks.paired_delta), 'interval': _interval(weeks.paired_delta)}
        result['delta_loss_scenario'] = _mean(weeks.delta_loss_scenario)
        for arm in ARMS:
            result[arm] = {'mean': _mean(weeks[arm]), 'weeks': int(weeks[arm].count()),
                           'missing': int(weeks[f'{arm}_missing'].sum()),
                           'turnover_mean': _mean(weeks[f'{arm}_turnover'])}
        result['mean_ic'] = {field: _mean(weeks[field]) for field in
                             ('momentum_ic', 'pullback_ic', 'leader_pullback_ic')}
        for cost in (2.5, 5):
            field = f'delta_at_{cost:g}bp_per_side'
            matched = weeks[field].notna()
            result[field] = {'mean': _mean(weeks[field]), 'weeks': int(matched.sum()),
                             'gross_on_same_weeks': _mean(weeks.loc[matched, 'paired_delta'])}
        interval = result['paired_delta']['interval']
        result['advance'] = bool(sample == 'final' and paired.mean() >= .95 and interval and interval[0] > 0
                                 and (result['delta_loss_scenario'] or 0) > 0
                                 and (result['delta_at_5bp_per_side']['mean'] or 0) > 0)
        result['years'] = {int(year): {'weeks': len(group), 'paired_weeks': int(group.paired_delta.count()),
                                      'delta': _mean(group.paired_delta)}
                           for year, group in weeks.groupby(weeks.decision.dt.year)}
        summaries[sample] = result
    return summaries


def run(source, output):
    observed = {name: file_digest(source / name) for name in ARCHIVE_HASHES}
    if observed != ARCHIVE_HASHES:
        mismatch = ', '.join(name for name in ARCHIVE_HASHES if observed[name] != ARCHIVE_HASHES[name])
        raise ValueError(f'archived source hash mismatch: {mismatch}')
    members = pd.read_parquet(source / 'members.parquet', filters=[('date', '<=', ARCHIVE_END)])
    prices = pd.read_parquet(source / 'prices.parquet', columns=['date', 'ticker', 'adj_close', 'volume'],
                             filters=[('date', '>=', pd.Timestamp(FIRST_YEAR - 1, 1, 1)),
                                      ('date', '<=', ARCHIVE_END)])
    no_trade = pd.read_csv(source / 'no_trade_days.csv', usecols=['date', 'ticker'], parse_dates=['date'])
    weekly = evaluate(weekly_panel(prices, members, no_trade))
    summary = summarize(weekly)
    output.mkdir(parents=True, exist_ok=True)
    weekly.to_csv(output / 'weekly.csv', index=False, float_format='%.10f')
    (output / 'summary.json').write_text(json.dumps({'source_sha256': observed, 'samples': summary},
                                                   indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = run(args.source, args.output)
    for sample, stats in result.items():
        print(f"{sample}: {stats['paired_weeks']}/{stats['weeks']} paired weeks; "
              f"delta {stats['paired_delta']['mean']:+.6f}; advance={stats['advance']}")


if __name__ == '__main__':
    main()
