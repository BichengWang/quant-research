"""Offline tests for the newer-strategy rules, their timing and the verdicts."""

import unittest

import numpy as np
import pandas as pd

from experiments.new_strategies import study


def sessions(start, end, holidays=()):
    return pd.bdate_range(start, end).drop(pd.DatetimeIndex(holidays))


def reversal_prices(days, negative, start=100.0):
    """Open and close paths with a negative daytime reversal exactly on the flagged days."""
    opens, closes, close = [], [], start
    for flag in negative:
        # Negative reversal: gap up, then fall. Otherwise gap down, then rise.
        opened = close * (1.01 if flag else 0.99)
        close = opened * (0.99 if flag else 1.02)
        opens.append(opened)
        closes.append(close)
    return pd.Series(opens, index=days), pd.Series(closes, index=days)


class Rebalancing(unittest.TestCase):

    def test_paper_drift_example(self):
        # The paper's footnote: stocks +10%, bonds flat takes a 60/40 portfolio to 66/106.
        self.assertAlmostEqual(study.drift(0.6, 0.10, 0.0), 66 / 106)

    def test_bands_reset_only_when_reached(self):
        days = sessions('2021-03-01', '2021-03-12')
        equity = pd.Series(0.0, index=days)
        equity.iloc[1] = 0.10                                       # deviation 2.264%
        threshold, calendar = study.rebalancing_signals(equity, pd.Series(0.0, index=days))
        deviation = 66 / 106 - 0.6
        self.assertAlmostEqual(threshold.iloc[1], deviation)
        # Bands 0.0%-2.2% reset at that close; 2.3%, 2.4% and 2.5% keep drifting.
        self.assertAlmostEqual(threshold.iloc[2], 3 / 26 * deviation)
        self.assertAlmostEqual(calendar.iloc[2], deviation)         # the monthly portfolio waits for month-end

    def test_calendar_resets_after_the_months_last_session(self):
        days = sessions('2021-03-24', '2021-04-09', holidays=['2021-04-02'])
        equity = pd.Series(0.0, index=days)
        equity.loc['2021-03-31'] = 0.10
        _, calendar = study.rebalancing_signals(equity, pd.Series(0.0, index=days))
        self.assertAlmostEqual(calendar.loc['2021-03-31'], 66 / 106 - 0.6)
        self.assertEqual(calendar.loc['2021-04-01'], 0.0)

    def test_month_end_and_reversal_positions(self):
        days = sessions('2021-03-01', '2021-04-09', holidays=['2021-04-02'])
        equity = pd.Series(0.0, index=days)
        equity.loc['2021-03-03'] = 0.01                             # March: stocks overweight until month-end
        weights = study.rebalancing_weights(equity, pd.Series(0.0, index=days))
        threshold, _ = study.rebalancing_signals(equity, pd.Series(0.0, index=days))
        modified = 2 * weights.SPY + threshold / study.THRESHOLD_SCALE
        expected = pd.Series(0.0, index=days)
        expected.loc['2021-03-25':'2021-03-31'] = -1.0              # last five sessions: sell stocks with the rebalancers
        expected.loc['2021-04-01'] = 1.0                            # first session: buy back, on March 26's signal
        pd.testing.assert_series_equal(modified.loc['2021-03-03':], expected.loc['2021-03-03':], check_names=False)
        pd.testing.assert_series_equal(weights.IEF, -weights.SPY, check_names=False)

    def test_later_prices_do_not_move_earlier_weights(self):
        days = sessions('2020-01-01', '2021-12-31')
        rng = np.random.default_rng(3)
        equity = pd.Series(rng.normal(0, 0.012, len(days)), index=days)
        bond = pd.Series(rng.normal(0, 0.004, len(days)), index=days)
        cut = days[300]
        moved = equity.where(days <= cut, equity * -2)
        original, changed = study.rebalancing_weights(equity, bond), study.rebalancing_weights(moved, bond)
        pd.testing.assert_frame_equal(original.loc[:cut], changed.loc[:cut])
        self.assertFalse(original.loc[cut:].equals(changed.loc[cut:]))

    def test_missing_return_after_start_raises(self):
        days = sessions('2021-03-01', '2021-03-12')
        equity = pd.Series(0.001, index=days)
        equity.iloc[0] = np.nan                                     # before IEF lists: fine
        equity.iloc[5] = np.nan                                     # a gap later: not fine
        with self.assertRaises(ValueError):
            study.rebalancing_signals(equity, pd.Series(0.0, index=days))


class TreasuryMonthEnd(unittest.TestCase):

    def test_holds_the_last_three_sessions_across_a_holiday(self):
        days = sessions('2021-05-17', '2021-06-08', holidays=['2021-05-31'])
        weights = study.treasury_weights(pd.Series(True, index=days)).IEF.loc[:'2021-05-31']
        held = weights[weights.eq(1)].index
        # Positions set at the closes of May 25-27 earn May 26, 27 and 28, the month's last three sessions.
        self.assertEqual(list(held), list(pd.to_datetime(['2021-05-25', '2021-05-26', '2021-05-27'])))

    def test_no_position_before_the_fund_exists(self):
        days = sessions('2021-05-17', '2021-06-08')
        weights = study.treasury_weights(pd.Series(days > pd.Timestamp('2021-05-27'), index=days)).IEF
        self.assertTrue(weights.loc[:'2021-05-27'].isna().all())


class DaytimeReversals(unittest.TestCase):

    def setUp(self):
        self.days = sessions('2019-01-01', '2021-02-18')
        rng = np.random.default_rng(11)
        self.negative = pd.Series(rng.random(len(self.days)) < 0.3, index=self.days)
        opens, closes = reversal_prices(self.days, self.negative)
        self.frames = {'open': opens.to_frame('A'), 'close': closes.to_frame('A'), 'adj_close': closes.to_frame('A')}

    def test_abnormal_frequency(self):
        score = study.abnormal_reversals(self.frames).A
        month = self.days.to_period('M')
        counted = pd.Series(True, index=self.days)
        counted.iloc[0] = False                                     # no previous close
        share = self.negative[counted].groupby(month[counted.to_numpy()]).mean()
        self.assertAlmostEqual(score.loc['2021-01'], share.loc['2021-01'] / share.loc['2020-01':'2020-12'].mean())
        self.assertTrue(np.isnan(score.loc['2019-12']))             # needs twelve earlier months
        self.assertTrue(np.isnan(score.loc['2021-02']))             # 14 sessions: below the 15-day minimum

    def test_a_split_does_not_change_the_score(self):
        # 2-for-1 split on January 12, 2021: raw prices before it are twice the adjusted ones.
        opens, closes = self.frames['open'].A, self.frames['close'].A
        before = self.days < pd.Timestamp('2021-01-12')
        split = {'open': opens.where(~before, opens * 2).to_frame('A'),
                 'close': closes.where(~before, closes * 2).to_frame('A'),
                 'adj_close': closes.to_frame('A')}
        expected = study.abnormal_reversals(self.frames)
        self.assertTrue(np.isfinite(expected.loc['2021-01', 'A']))
        pd.testing.assert_frame_equal(study.abnormal_reversals(split), expected)

    def test_later_prices_do_not_move_earlier_scores(self):
        cut = self.days[400]
        opens, closes = reversal_prices(self.days, self.negative | (self.days > cut))
        moved = {'open': opens.to_frame('A'), 'close': closes.to_frame('A'), 'adj_close': closes.to_frame('A')}
        original, changed = study.abnormal_reversals(self.frames), study.abnormal_reversals(moved)
        earlier = slice(None, cut.to_period('M') - 1)
        self.assertTrue(original.loc[earlier].notna().any().all())
        pd.testing.assert_frame_equal(original.loc[earlier], changed.loc[earlier])
        self.assertFalse(original.loc[cut.to_period('M'):].equals(changed.loc[cut.to_period('M'):]))


class Deciles(unittest.TestCase):

    def test_ranks_the_as_of_roster(self):
        days = sessions('2021-01-25', '2021-02-26')
        tickers = [f'S{i:02d}' for i in range(25)]
        score = pd.DataFrame([np.arange(25, dtype=float)] * 2, index=pd.PeriodIndex(['2021-01', '2021-02'], freq='M'),
                             columns=tickers)
        rosters = pd.Series({pd.Timestamp('2020-12-31'): tuple(tickers[:20]),
                             pd.Timestamp('2021-02-15'): tuple(tickers[5:])})
        weights, coverage = study.decile_weights(score, days, rosters)
        january = weights.loc['2021-01-29']
        self.assertEqual(sorted(january[january > 0].index), ['S18', 'S19'])
        self.assertEqual(sorted(january[january < 0].index), ['S00', 'S01'])
        self.assertAlmostEqual(january.abs().sum(), 1.0)
        february = weights.loc['2021-02-26']
        self.assertEqual(sorted(february[february > 0].index), ['S23', 'S24'])
        self.assertEqual(sorted(february[february < 0].index), ['S05', 'S06'])
        self.assertTrue(weights.loc[:'2021-01-28'].isna().all().all())  # nothing before the first decision
        self.assertEqual(list(coverage), [1.0, 1.0])


class Verdicts(unittest.TestCase):

    def test_holm(self):
        adjusted = study.holm({'a': 0.01, 'b': 0.04, 'c': 0.03})
        for name, value in {'a': 0.03, 'c': 0.06, 'b': 0.06}.items():
            self.assertAlmostEqual(adjusted[name], value)

    def gate(self, **changes):
        return {'sharpe': 1.0, 'interval_95': [0.2, 1.8], 'holm_p': 0.01, 'double_cost_sharpe': 0.8,
                'late_sharpe': 0.5, 'hold_sharpe': 0.6} | changes

    def test_verdicts(self):
        self.assertEqual(study.verdict(self.gate()), 'works')
        self.assertEqual(study.verdict(self.gate(holm_p=0.2)), 'promising')
        self.assertEqual(study.verdict(self.gate(holm_p=0.2, interval_95=[-0.1, 1.8])), 'failed')
        self.assertEqual(study.verdict(self.gate(hold_sharpe=1.2)), 'failed')   # timing that loses to holding
        self.assertEqual(study.verdict(self.gate(late_sharpe=-0.1)), 'failed')
        self.assertEqual(study.verdict(self.gate(hold_sharpe=None)), 'works')   # long-short book: no hold bar


if __name__ == '__main__':
    unittest.main()
