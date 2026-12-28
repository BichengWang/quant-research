"""Offline tests for the weekly ranking: features, labels, folds, selection, timing and the bootstrap."""

import unittest

import numpy as np
import pandas as pd

from backtest.engine import run
from experiments.multi_indicator_ranking import study
from quant_research.market import Bar
from quant_research.td9 import signals_at_open

DAYS = pd.bdate_range('1990-01-01', '1992-06-30').drop([pd.Timestamp('1991-07-04'), pd.Timestamp('1991-09-02')])
TICKERS = [f'S{i:02d}' for i in range(12)]


def walk(seed=1, days=DAYS, columns=TICKERS):
    steps = np.random.default_rng(seed).normal(0.0003, 0.015, (len(days), len(columns)))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=days, columns=list(columns))


def sample(close, rosters=None):
    market = pd.DataFrame({s: walk(9, close.index, ['x']).x for s in study.SYMBOLS})
    market['^VIX3M'] = market['^VIX'] * 1.1
    if rosters is None:
        rosters = pd.Series({close.index[0]: tuple(close.columns)})
    zero = pd.Series(0.0, index=close.index)
    return study.Data(close, rosters, market, zero + 1, zero)


class Features(unittest.TestCase):
    def test_td9_flags_match_the_repository_signals(self):
        close = walk(3, columns=['A']).A
        frame = study.ticker_features(close)
        bars = [Bar(d.date(), p, p, p, 0.0) for d, p in close.items()]
        for period, buy, sell in (('daily', 'buy9_day', 'sell9_day'), ('weekly', 'buy9_week', 'sell9_week')):
            expected = signals_at_open(bars, period)       # keyed by the session after the completed bar
            got = {}
            for side, column in (('buy', buy), ('sell', sell)):
                for day in frame.index[frame[column].eq(1)]:
                    after = close.index[close.index > day]
                    if len(after):
                        got[after[0].date()] = side
            self.assertTrue(expected)
            self.assertEqual(got, expected, period)

    def test_count_runs_past_nine_and_equality_resets(self):
        count = study.td_count(np.r_[np.arange(1.0, 16.0), 12.0])   # the last close equals the one 4 bars back
        self.assertTrue(np.isnan(count[:4]).all())
        np.testing.assert_array_equal(count[4:], [*range(1, 12), 0])

    def test_nothing_changes_when_later_prices_do(self):
        close = walk()
        cut = close.index[-120]
        changed = close.copy()
        changed.loc[changed.index > cut] *= np.linspace(1, 3, (close.index > cut).sum())[:, None]
        a, b = (study.build(sample(c))[0] for c in (close, changed))
        columns = ['decision', 'ticker', 'mom', *study.SETS['full']]
        known = a.decision <= cut
        pd.testing.assert_frame_equal(a.loc[known, columns], b.loc[known, columns])
        settled = a.known <= cut
        pd.testing.assert_series_equal(a.label[settled], b.label[settled])
        self.assertFalse(a.ret.equals(b.ret))


class Labels(unittest.TestCase):
    def test_sessions_around_a_monday_holiday(self):
        table = study.weeks(DAYS).set_index('decision')
        row = table.loc['1991-08-30']                      # Labor Day, September 2, 1991, is closed
        self.assertEqual((row.entry, row.exit), (pd.Timestamp('1991-09-03'), pd.Timestamp('1991-09-09')))
        self.assertTrue((table.index < table.entry).all() and (table.entry < table.exit).all())

    def test_return_runs_from_entry_close_to_exit_close(self):
        close = walk()
        row = study.build(sample(close))[0].iloc[50]
        self.assertAlmostEqual(row.ret, close.at[row.exit, row.ticker] / close.at[row.entry, row.ticker] - 1)

    def test_halted_stock_exits_at_its_next_trade_and_a_takeover_at_its_last(self):
        close = walk()
        week = study.weeks(close.index).iloc[80]
        resume = close.index[close.index.get_loc(week.exit) + 7]
        close.loc[(close.index > week.entry) & (close.index < resume), 'S00'] = np.nan
        close.loc[resume, 'S00'] = 1.0                                       # halted, then collapses
        close.loc[close.index > week.entry + pd.Timedelta('1D'), 'S01'] = np.nan
        panel = study.build(sample(close))[0]
        rows = panel.loc[panel.decision.eq(week.decision)].set_index('ticker')
        self.assertAlmostEqual(rows.ret.S00, 1 / close.at[week.entry, 'S00'] - 1)
        self.assertAlmostEqual(rows.ret.S01, close.S01.dropna().iloc[-1] / close.at[week.entry, 'S01'] - 1)
        # The takeover is only settled 60 sessions on, and it holds back the whole week's ranks.
        settled = close.index[close.index.get_loc(week.exit) + study.RESUME]
        self.assertEqual(set(rows.known), {settled})
        _, known = study.exits(close[['S00']])
        self.assertEqual(known[close.index.get_loc(week.exit), 0], close.index.get_loc(resume))
        before = panel.loc[panel.decision.lt(week.decision)]
        self.assertTrue((before.known == before.exit).all())

    def test_a_stock_without_an_entry_close_has_no_label(self):
        close = walk()
        week = study.weeks(close.index).iloc[80]
        close.loc[week.entry, 'S00'] = np.nan
        panel = study.build(sample(close))[0]
        rows = panel.loc[panel.decision.eq(week.decision)].set_index('ticker')
        self.assertTrue(np.isnan(rows.label.S00))
        self.assertEqual(rows.label.count(), len(TICKERS) - 1)
        self.assertAlmostEqual(rows.label.mean(), 0)

    def test_flat_quotes_of_a_halted_stock_are_not_trades(self):
        rows = pd.DataFrame({'ticker': 'A', 'date': DAYS[:7], 'adj_close': [10, 10, 11, 11, 11, 0.5, 0.5],
                             'volume': [100, 90, 120, 0, 0.5, 900, np.nan], 'source': 'x'})
        self.assertEqual(study.traded(rows).tolist(), [True, True, True, False, False, True, True])
        rows.loc[2, 'source'] = 'carried-patch'
        self.assertFalse(study.traded(rows)[2])


class Universe(unittest.TestCase):
    def test_only_members_on_the_decision_date(self):
        close = walk()
        join = study.weeks(close.index).decision.iloc[80]
        rosters = pd.Series({close.index[0]: tuple(TICKERS[1:]), join: tuple(TICKERS)})
        panel = study.build(sample(close, rosters))[0]
        self.assertEqual(panel.decision[panel.ticker.eq('S00')].min(), join)

    def test_a_year_of_closes_is_required(self):
        close = walk()
        panel = study.build(sample(close))[0]
        self.assertEqual(panel.decision.min(), next(d for d in study.weeks(DAYS).decision if d >= DAYS[252]))


class Folds(unittest.TestCase):
    def test_training_outcomes_are_known_before_the_first_decision(self):
        close = walk()
        panel = study.build(sample(close))[0]
        train, test = study.fold(panel, 1992)
        first = panel.decision[test].min()
        self.assertEqual(first, pd.Timestamp('1992-01-03'))
        self.assertLess(panel.known[train].max(), first)
        self.assertEqual(panel.decision[train].max(), pd.Timestamp('1991-12-20'))    # exits on December 30
        self.assertFalse((train & test).any())

    def test_scores_ignore_later_prices(self):
        close = walk()
        changed = close.copy()
        cut = pd.Timestamp('1992-01-31')
        changed.loc[changed.index > cut] *= np.linspace(1, 3, (close.index > cut).sum())[:, None]
        chosen = {name: {'leaves': 4, 'trees': 5, 'min_rows': 20} for name in study.SETS}
        a, b = (study.predict(study.build(sample(c))[0], [1992], chosen)[0] for c in (close, changed))
        early = a.decision <= cut
        self.assertEqual(early.sum(), 5 * len(TICKERS))
        for arm in study.ARMS:
            pd.testing.assert_series_equal(a[arm][early], b[arm][early])

    def test_predictions_flow_into_books_and_tests(self):
        data = sample(walk())
        chosen = {name: {'leaves': 4, 'trees': 5, 'min_rows': 20} for name in study.SETS}
        scores, importance = study.predict(study.build(data)[0], [1992], chosen)
        metrics, ic, active, daily = study.evaluate(data, scores, 'holdout')
        result, verdicts = study.tests(ic, metrics)
        self.assertEqual(set(scores.symbol), set(TICKERS))
        self.assertEqual(set(verdicts), {'indicators_help_rank', 'market_context_helps', 'tradable'})
        main = metrics.loc[metrics.cost_bp.eq(5) & metrics.late.eq(0)].set_index('book')
        self.assertEqual(main.holdings['full'], 2)
        self.assertEqual(main.holdings['ew'], 12)
        self.assertEqual(result['H3']['value'], main.ir['full'])
        self.assertAlmostEqual(importance.groupby('arm').gain.sum().max(), 1)
        self.assertEqual(study.deciles(scores, 'holdout').groupby('arm').size().max(), 10)
        weeks = scores.decision.nunique()
        self.assertEqual({len(a) for (_, _, late), a in active.items() if not late}, {weeks})

    def test_prediction_ignores_the_labels_it_is_scored_on(self):
        panel = study.build(sample(walk()))[0]
        chosen = {name: {'leaves': 4, 'trees': 5, 'min_rows': 20} for name in study.SETS}
        a, _ = study.predict(panel, [1992], chosen)
        panel.loc[panel.decision.dt.year.eq(1992), ['label', 'ret']] *= -1
        b, _ = study.predict(panel, [1992], chosen)
        self.assertGreater(a.full.std(), 0)
        for arm in study.SETS:
            pd.testing.assert_series_equal(a[arm], b[arm])


class Books(unittest.TestCase):
    def ranks(self, rows):
        frame = pd.DataFrame(rows, columns=TICKERS, dtype=float)
        frame.index = DAYS[:len(frame)]
        return frame

    def test_ties_go_to_the_first_ticker(self):
        scores = pd.DataFrame({'decision': DAYS[0], 'symbol': TICKERS[::-1], 'mom': 0.0})
        ranks = study.rank_table(scores, 'mom', TICKERS)
        self.assertEqual(ranks.iloc[0].tolist(), list(range(1, 13)))
        self.assertEqual(study.picks(ranks).iloc[0].sum(), 2)                  # ceil(12 / 10)

    def test_slow_book_keeps_a_stock_until_it_leaves_the_top_30_percent(self):
        first = np.arange(1, 13)
        second = first.copy()
        second[[0, 3]] = [4, 1]                              # S00 falls to 4 = ceil(0.3 × 12): kept
        third = second.copy()
        third[[0, 4]] = [5, 4]                               # S00 falls to 5: sold for the best not held
        fourth = third.astype(float)
        fourth[1] = np.nan                                   # S01 is no longer eligible
        got = study.picks(self.ranks([first, second, third, fourth]), slow=True)
        names = [list(got.columns[row]) for row in got.to_numpy()]
        self.assertEqual(names[:3], [['S00', 'S01'], ['S00', 'S01'], ['S01', 'S03']])
        self.assertEqual(names[3], ['S02', 'S03'])
        fast = study.picks(self.ranks([first, second]))
        self.assertEqual(list(fast.columns[fast.iloc[1]]), ['S01', 'S03'])

    def test_decisions_trade_at_the_next_close_and_late_ones_a_session_after(self):
        close = walk()
        panel = study.book(close)
        decision = pd.Timestamp('1991-08-30')
        weights = pd.DataFrame(0.0, index=[decision], columns=TICKERS)
        weights['S03'] = 1.0
        for late, day in ((0, '1991-09-03'), (1, '1991-09-04')):
            trades = study.replay(panel, weights, decision, None, 5.0, late).trades
            self.assertEqual(trades.day.tolist(), [pd.Timestamp(day)])
            self.assertAlmostEqual(trades.price[0], close.at[pd.Timestamp(day), 'S03'])

    def test_weekly_active_return_equals_the_label_for_one_stock_without_costs(self):
        close = walk()
        week = study.weeks(close.index).iloc[80]
        weights = pd.DataFrame(0.0, index=[week.decision], columns=TICKERS)
        weights['S03'] = 1.0
        equity = run(study.book(close), weights, study.execution(0.0), start=week.entry, end=week.exit).equity
        active = study.weekly_active(equity, equity * 0 + 1, [week.entry, week.exit])
        self.assertAlmostEqual(active.iloc[0], close.at[week.exit, 'S03'] / close.at[week.entry, 'S03'] - 1)


class Statistics(unittest.TestCase):
    def test_rank_correlation(self):
        panel = pd.DataFrame({'decision': [DAYS[0]] * 5 + [DAYS[1]] * 5,
                              'label': [1, 2, 3, 4, np.nan, 1, 2, 3, 4, 5]})
        score = pd.Series([1, 2, 4, 3, 9, 5, 4, 3, 2, 1.0])
        ic = study.weekly_ic(panel, score)
        self.assertAlmostEqual(ic.iloc[0], panel.label[:4].corr(score[:4], method='spearman'))
        self.assertAlmostEqual(ic.iloc[1], -1)

    def test_bootstrap_separates_a_mean_from_zero(self):
        noise = np.random.default_rng(0).normal(0, 1, 400)
        noise -= noise.mean()
        null, shifted = study.test_mean(noise), study.test_mean(noise + 0.3)
        self.assertTrue(null['low'] < 0 < null['high'])
        self.assertAlmostEqual(null['p'], 0.5, delta=0.05)
        self.assertGreater(shifted['low'], 0)
        self.assertLess(shifted['p'], 0.001)
        blocks = study.draws(400)
        self.assertEqual(set(np.diff(blocks[0][:13]) % 400), {1})

    def test_best_setting_per_feature_set(self):
        grid = pd.DataFrame({'set': ['a', 'a', 'b'], 'leaves': [4, 8, 4], 'trees': [50, 50, 150],
                             'min_rows': [500, 500, 5000], 'mean_ic': [0.01, 0.02, -0.01]})
        chosen = study.choose(grid)
        self.assertEqual(chosen['a']['leaves'], 8)
        self.assertEqual(chosen['b'], {'leaves': 4, 'trees': 150, 'min_rows': 5000, 'grid_ic': -0.01})


if __name__ == '__main__':
    unittest.main()
