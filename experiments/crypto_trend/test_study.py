"""Offline tests for the crypto trend study's filters, timing, accounting and statistics."""

import unittest

import numpy as np
import pandas as pd

from experiments.crypto_trend import study


def make_frame(dates, close, quote_volume=1.0):
    close = pd.Series(close, index=dates, dtype=float)
    volume = pd.Series(quote_volume, index=dates, dtype=float) if np.isscalar(quote_volume) \
        else pd.Series(quote_volume, index=dates, dtype=float)
    return pd.DataFrame({'open': close, 'high': close, 'low': close, 'close': close,
                         'volume': volume, 'quote_volume': volume})


class Filters(unittest.TestCase):

    def test_name_filters(self):
        exceptions = ['AMBUSDT', 'ARBUSDT', 'BBUSDT', 'BNBUSDT', 'CKBUSDT', 'DGBUSDT', 'MOBUSDT',
                      'PHBUSDT', 'SHIBUSDT', 'TRBUSDT', 'VIBUSDT', 'YBUSDT']
        pairs = ['BTCUSDT', 'ETHUSDT', 'WBTCUSDT', 'BETHUSDT', 'WBETHUSDT', 'BNSOLUSDT',
                 'USDCUSDT', 'DAIUSDT', 'EURUSDT', 'USTCUSDT', 'UUSDT', 'XAUTUSDT', 'XUSDUSDT',
                 'BULLUSDT', 'BEARUSDT', 'BTCUPUSDT', 'ETHDOWNUSDT', 'SOLBULLUSDT', 'SOLBEARUSDT',
                 'SUPERUPUSDT', 'AAPLBUSDT', 'BBBUSDT', 'LUNAUSDT', 'SOLUSDT', 'PEPEUSDT'] + exceptions
        kept, excluded = study.filter_pairs(pairs)
        self.assertEqual(set(kept), set(exceptions) | {'SUPERUPUSDT', 'LUNAUSDT', 'SOLUSDT', 'PEPEUSDT'})
        self.assertEqual(excluded, {'bitcoin_ether_tracker': 6, 'stablecoin_fiat_gold': 7,
                                    'leveraged': 6, 'tokenized_stock': 2})


class Pieces(unittest.TestCase):

    def test_split_at_missing_day_with_reused_symbol(self):
        dates = pd.date_range('2020-01-01', '2020-01-05', freq='D')
        later = pd.date_range('2020-01-07', '2020-01-09', freq='D')
        all_dates = dates.append(later)
        frame = make_frame(all_dates, list(np.arange(1.0, 6.0)) + list(np.arange(100.0, 103.0)))
        pieces = study.split_pair('LUNAUSDT', frame)
        self.assertEqual(list(pieces), ['LUNAUSDT#1', 'LUNAUSDT#2'])
        self.assertEqual(pieces['LUNAUSDT#1'].index[-1], pd.Timestamp('2020-01-05'))
        self.assertEqual(pieces['LUNAUSDT#2'].index[0], pd.Timestamp('2020-01-07'))
        self.assertNotIn(pd.Timestamp('2020-01-06'), pieces['LUNAUSDT#1'].index)
        panel, _ = study.build_panel(pieces, end=pd.Timestamp('2020-01-09'))
        self.assertTrue(np.isnan(panel.close.loc['2020-01-06', 'LUNAUSDT#1']))
        self.assertTrue(np.isnan(panel.open.loc['2020-01-07', 'LUNAUSDT#2']))
        self.assertAlmostEqual(panel.open.loc['2020-01-08', 'LUNAUSDT#2'], 100.0)
        self.assertAlmostEqual(panel.open.loc['2020-01-02', 'LUNAUSDT#1'], 1.0)
        self.assertEqual(list(study.split_pair('SOLUSDT', frame.iloc[:5])), ['SOLUSDT#1'])


class RankingAndDates(unittest.TestCase):

    def test_volume_ranking_and_membership_dates(self):
        dates = pd.date_range('2019-11-01', '2020-02-29', freq='D')
        names = [f'C{i:02d}' for i in range(1, 25)]
        close = pd.DataFrame(100.0, index=dates, columns=names)
        volume = pd.DataFrame(1.0, index=dates, columns=names)
        volume.loc[dates >= pd.Timestamp('2020-01-01'), 'C21'] = 2.0
        volume.loc[dates <= pd.Timestamp('2019-11-10'), 'C22'] = 100.0
        close.loc['2020-01-31', 'C23'] = np.nan
        close.loc[dates < pd.Timestamp('2020-01-01'), 'C24'] = np.nan
        volume.loc[dates < pd.Timestamp('2020-01-01'), 'C24'] = np.nan
        volume.loc[dates >= pd.Timestamp('2020-01-01'), 'C24'] = 50.0
        months = [pd.Timestamp(d) for d in ('2019-11-30', '2019-12-31', '2020-01-31', '2020-02-29')]
        selections = study.monthly_members(close, volume, months)
        self.assertEqual(len(selections[months[0]]), 0)
        first = next(day for day in months if len(selections[day]) >= study.MIN_MEMBERS)
        self.assertEqual(first, pd.Timestamp('2019-12-31'))
        jan = selections[pd.Timestamp('2020-01-31')]
        self.assertEqual(len(jan), 20)
        self.assertEqual(jan[0][0], 'C21')
        names_jan = {piece for piece, _ in jan}
        self.assertIn('C19', names_jan)
        self.assertNotIn('C20', names_jan)
        self.assertNotIn('C22', names_jan)      # old spike outside the last 30 days does not count
        self.assertNotIn('C23', names_jan)      # no bar on the ranking day
        self.assertNotIn('C24', names_jan)      # fewer than 50 consecutive bars
        feb = selections[pd.Timestamp('2020-02-29')]
        self.assertEqual(feb[0][0], 'C24')
        self.assertNotIn('C23', {piece for piece, _ in feb})  # missing Jan 31 breaks the 50-day run
        self.check_membership_dates()

    def check_membership_dates(self):
        dates = pd.date_range('2019-11-01', '2020-03-31', freq='D')
        pieces = {name: make_frame(dates, np.linspace(100, 120, len(dates))) for name in ('A#1', 'B#1', 'C#1')}
        panel, _ = study.build_panel(pieces, end=dates[-1])
        selections = {pd.Timestamp('2020-01-31'): [('A#1', 1.0), ('B#1', 1.0)],
                      pd.Timestamp('2020-02-29'): [('B#1', 1.0), ('C#1', 1.0)]}
        hold = study.hold_decisions(panel, selections)
        self.assertEqual(list(hold.index), [pd.Timestamp('2020-01-31'), pd.Timestamp('2020-02-29')])
        self.assertAlmostEqual(hold.loc['2020-01-31', 'A#1'], 0.5)
        self.assertAlmostEqual(hold.loc['2020-01-31', 'C#1'], 0.0)
        self.assertAlmostEqual(hold.loc['2020-02-29', 'B#1'], 0.5)
        self.assertAlmostEqual(hold.loc['2020-02-29', 'A#1'], 0.0)
        trend = study.trend_decisions(panel, selections, pd.Timestamp('2020-01-31'), end=dates[-1])
        self.assertEqual(list(trend.index), [pd.Timestamp('2020-01-31'), pd.Timestamp('2020-02-29')])


class Causality(unittest.TestCase):

    def test_signals_and_membership_unchanged_by_later_prices(self):
        dates = pd.date_range('2019-05-01', '2019-12-31', freq='D')
        rng = np.random.default_rng(7)
        names = ['P1#1', 'P2#1', 'P3#1', 'P4#1']
        closes = 100 * np.exp(np.cumsum(rng.normal(0.001, 0.03, (len(dates), len(names))), axis=0))
        volumes = rng.uniform(1, 10, (len(dates), len(names)))
        pieces = {name: make_frame(dates, closes[:, i], volumes[:, i]) for i, name in enumerate(names)}
        panel, volume = study.build_panel(pieces, end=dates[-1])
        cutoff = pd.Timestamp('2019-10-15')
        moved = {}
        shock = np.exp(rng.normal(0.0, 0.5, (len(dates), len(names))))
        for i, name in enumerate(names):
            frame = pieces[name].copy()
            later = frame.index > cutoff
            frame.loc[later, ['open', 'high', 'low', 'close']] *= shock[later, i, None]
            scale = rng.uniform(0.2, 5.0, int(later.sum()))
            for column in ('volume', 'quote_volume'):
                frame.loc[later, column] *= scale
            moved[name] = frame
        panel2, volume2 = study.build_panel(moved, end=dates[-1])
        months = pd.date_range('2019-05-01', '2019-12-31', freq='ME')
        before = study.monthly_members(panel.close, volume, months)
        after = study.monthly_members(panel2.close, volume2, months)
        signal_before = study.trend_signal(panel.close)
        signal_after = study.trend_signal(panel2.close)
        pd.testing.assert_frame_equal(signal_before.loc[:cutoff], signal_after.loc[:cutoff])
        self.assertFalse(signal_before.loc[cutoff:].equals(signal_after.loc[cutoff:]))
        for day in months:
            if day <= cutoff:
                self.assertEqual(before[day], after[day])
        first = pd.Timestamp('2019-08-31')
        weight_before = study.trend_decisions(panel, before, first, end=dates[-1])
        weight_after = study.trend_decisions(panel2, after, first, end=dates[-1])
        pd.testing.assert_frame_equal(weight_before.loc[:cutoff], weight_after.loc[:cutoff])


class ExecutionAndAccounting(unittest.TestCase):

    def test_fills_at_the_signal_close(self):
        dates = pd.date_range('2020-01-01', '2020-01-10', freq='D')
        panel, _ = study.build_panel({'X#1': make_frame(dates, np.arange(100.0, 110.0))}, end=dates[-1])
        signal_day = dates[3]
        weights = pd.DataFrame({'X#1': [1.0]}, index=[signal_day])
        result = study.run(panel, weights, study.execution('trend', 'normal'), start=dates[4], end=dates[-1])
        self.assertEqual(len(result.trades), 1)
        trade = result.trades.iloc[0]
        self.assertEqual(trade.day, dates[4])
        self.assertAlmostEqual(trade.price, panel.close.loc[signal_day, 'X#1'])
        self.assertAlmostEqual(panel.open.loc[dates[4], 'X#1'], panel.close.loc[signal_day, 'X#1'])

    def test_cost_arithmetic(self):
        dates = pd.date_range('2020-01-01', '2020-01-05', freq='D')
        panel, _ = study.build_panel({'X#1': make_frame(dates, np.full(len(dates), 100.0))}, end=dates[-1])
        weights = pd.DataFrame({'X#1': [1.0]}, index=[dates[0]])
        result = study.run(panel, weights, study.execution('trend', 'normal'), start=dates[1], end=dates[-1])
        trade = result.trades.iloc[0]
        value = abs(trade.shares * trade.price)
        self.assertAlmostEqual(trade.cost / value, 0.002)
        expected_equity = study.CAPITAL - trade.cost
        self.assertAlmostEqual(result.equity.iloc[0], expected_equity)
        self.assertAlmostEqual(result.returns.iloc[0], expected_equity / study.CAPITAL - 1)
        doubled = study.run(panel, weights, study.execution('trend', 'double_cost'), start=dates[1], end=dates[-1])
        double_trade = doubled.trades.iloc[0]
        self.assertAlmostEqual(double_trade.cost / abs(double_trade.shares * double_trade.price), 0.004)
        self.assertEqual(study.execution('btc_trend', 'normal').fee_bps, 10.0)
        self.assertEqual(study.execution('btc_trend', 'double_cost').fee_bps, 20.0)

        partial = pd.DataFrame({'X#1': [0.5]}, index=[dates[0]])
        part = study.run(panel, partial, study.execution('trend', 'normal'), start=dates[1], end=dates[-1])
        rf = pd.Series(0.0004, index=panel.days)
        excess = study.excess_returns(part, panel, rf)
        first = part.trades.iloc[0]
        paid = abs(first.shares * first.price)
        cash = study.CAPITAL - paid - first.cost
        invested = paid / (cash + paid)
        self.assertAlmostEqual(part.returns.iloc[0], -first.cost / study.CAPITAL)
        self.assertAlmostEqual(excess.iloc[0], part.returns.iloc[0] - invested * 0.0004)
        self.assertAlmostEqual(excess.iloc[1], 0.0 - invested * 0.0004)

    def test_coin_stops_trading_while_held(self):
        dates = pd.date_range('2019-11-01', '2020-03-31', freq='D')
        a_dates = dates[dates <= pd.Timestamp('2020-02-15')]
        pieces = {
            'A#1': make_frame(a_dates, np.linspace(100, 200, len(a_dates))),
            'B#1': make_frame(dates, np.linspace(100, 130, len(dates))),
        }
        panel, _ = study.build_panel(pieces, end=dates[-1])
        first = pd.Timestamp('2019-12-31')
        selections = {first: [('A#1', 1.0), ('B#1', 1.0)],
                      pd.Timestamp('2020-02-29'): [('B#1', 1.0)]}
        weights = study.trend_decisions(panel, selections, first, end=dates[-1])
        self.assertEqual(list(weights.index), [first, pd.Timestamp('2020-02-29')])
        self.assertAlmostEqual(weights.loc[first, 'A#1'], 0.5)
        self.assertAlmostEqual(weights.loc[pd.Timestamp('2020-02-29'), 'A#1'], 0.0)
        self.assertAlmostEqual(weights.loc[pd.Timestamp('2020-02-29'), 'B#1'], 1.0)
        rf = pd.Series(0.0, index=panel.days)
        result, _ = study.run_case(panel, weights, rf, 'trend', 'normal', first)
        sales = result.trades.loc[(result.trades.symbol == 'A#1') & (result.trades.shares < 0)]
        self.assertEqual(len(sales), 1)
        self.assertEqual(sales.iloc[0].day, pd.Timestamp('2020-02-16'))
        self.assertAlmostEqual(sales.iloc[0].price, panel.close.loc['2020-02-15', 'A#1'])
        self.assertTrue((result.shares.loc['2020-02-16':, 'A#1'] == 0).all())
        b_shares = result.shares.loc['2020-02-17':'2020-02-29', 'B#1']
        self.assertEqual(b_shares.nunique(), 1)
        cash = result.cash.loc['2020-02-17':'2020-02-29']
        self.assertTrue(np.allclose(cash.to_numpy(), cash.iloc[0]))
        middle = result.trades.loc[(result.trades.day >= '2020-02-17') & (result.trades.day <= '2020-02-29')]
        self.assertTrue(middle.empty)
        march = result.trades.loc[result.trades.day == pd.Timestamp('2020-03-01')]
        self.assertIn('B#1', set(march.symbol))
        self.assertGreater(result.weights.loc['2020-03-01', 'B#1'], 0.99)


class Statistics(unittest.TestCase):

    def test_paired_bootstrap(self):
        rng = np.random.default_rng(11)
        n = 180
        btc = rng.uniform(0.0, 0.004, n)
        trend = 0.001 + 0.5 * btc
        first = study.bootstrap_tests(trend, trend, btc, reps=120, block=30, seed=41)
        second = study.bootstrap_tests(trend, trend, btc, reps=120, block=30, seed=41)
        self.assertEqual(first, second)
        self.assertGreater(first['H1']['statistic'], 0)
        self.assertEqual(first['H1']['p_value'], 0.0)
        self.assertEqual(first['H2']['statistic'], 0.0)
        self.assertEqual(first['H2']['p_value'], 1.0)
        self.assertEqual(first['H2']['interval_95'], [0.0, 0.0])
        self.assertAlmostEqual(first['H3']['statistic'], 365 * 0.001, places=10)
        self.assertAlmostEqual(first['H3']['interval_95'][0], 365 * 0.001, places=10)
        self.assertAlmostEqual(first['H3']['interval_95'][1], 365 * 0.001, places=10)
        self.assertEqual(first['H3']['p_value'], 0.0)

    def test_holm_adjustment(self):
        adjusted = study.holm({'H1': 0.01, 'H2': 0.04, 'H3': 0.03})
        self.assertEqual(adjusted, {'H1': 0.03, 'H2': 0.06, 'H3': 0.06})
        self.assertEqual(study.holm({'a': 0.04, 'b': 0.04, 'c': 0.04}), {'a': 0.12, 'b': 0.12, 'c': 0.12})
        self.assertEqual(study.holm({'a': 0.5, 'b': 0.6, 'c': 0.7}), {'a': 1.0, 'b': 1.0, 'c': 1.0})


if __name__ == '__main__':
    unittest.main()
