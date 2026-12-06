import unittest

import numpy as np
import pandas as pd

from experiments.weekly_indicators.study import evaluate, summarize, weekly_panel


class WeeklyPanelTest(unittest.TestCase):
    def test_membership_holiday_gaps_and_future_marks(self):
        holiday = pd.Timestamp('2022-01-17')
        decision = pd.Timestamp('2022-01-14')
        start = pd.Timestamp('2022-01-18')
        finish = pd.Timestamp('2022-01-24')
        days = pd.bdate_range(end='2022-01-28', periods=300).drop(holiday)
        bars = pd.concat([
            pd.DataFrame({'date': days, 'ticker': ticker, 'adj_close': 1.01 ** np.arange(len(days)),
                          'volume': 100})
            for ticker in ('SPY', 'A', 'B', 'C')
        ], ignore_index=True)
        members = pd.DataFrame({'date': [days[0], days[0], start],
                                'ticker': ['A', 'C', 'B']})
        excluded = pd.DataFrame({'date': [decision, start], 'ticker': ['C', 'A']})
        first = weekly_panel(bars, members, excluded)
        week = first.loc[first.decision.eq(decision)].set_index('ticker')
        self.assertEqual(week.index.tolist(), ['A', 'C'])
        self.assertEqual((week.entry.iloc[0], week.exit.iloc[0]), (start, finish))
        self.assertAlmostEqual(week.loc['A', 'momentum'], 1.01 ** 231 - 1)
        self.assertAlmostEqual(week.loc['A', 'pullback'], 1 - 1.01 ** 5)
        self.assertTrue(np.isnan(week.loc['C', 'momentum']))
        self.assertTrue(np.isnan(week.loc['A', 'forward_return']))
        self.assertAlmostEqual(week.loc['C', 'forward_return'], 1.01 ** 4 - 1)
        later = bars.date.ge(start) & bars.ticker.eq('C')
        bars.loc[later & bars.date.eq(finish), 'adj_close'] *= 2
        second = weekly_panel(bars, members, excluded)
        features = ['decision', 'ticker', 'momentum', 'pullback']
        pd.testing.assert_frame_equal(first.loc[first.decision.le(decision), features],
                                      second.loc[second.decision.le(decision), features])
        self.assertGreater(second.loc[second.decision.eq(decision) & second.ticker.eq('C'),
                                      'forward_return'].item(), 1)

    def test_cross_sample_outcome_not_scored(self):
        dates = pd.to_datetime(['2021-12-17', '2021-12-20', '2021-12-23',
                                '2021-12-27', '2021-12-31', '2022-01-03'])
        bars = pd.DataFrame({'date': dates, 'ticker': 'SPY', 'adj_close': 100., 'volume': 100})
        members = pd.DataFrame({'date': [dates[0]], 'ticker': ['SPY']})
        panel = weekly_panel(bars, members, bars.iloc[:0][['date', 'ticker']])
        self.assertEqual(panel.decision.tolist(), [dates[0]])
        self.assertEqual((panel.entry.item(), panel.exit.item()), (dates[1], dates[3]))


class IndicatorEvidenceTest(unittest.TestCase):
    def test_ties_missing_marks_and_turnover_do_not_change_picks(self):
        def week(day, returns, momentum):
            return pd.DataFrame({'decision': pd.Timestamp(day), 'sample': 'final',
                                 'ticker': list('CBADEFGHIJ'), 'forward_return': returns,
                                 'momentum': momentum, 'pullback': [4, 6, 1, 5, 0, 0, 0, 0, 0, 0]})

        first = week('2022-01-07', [.01, np.nan, .03, .09, 0, 0, 0, 0, 0, 0],
                     [5, 9, 9, 6, 0, 0, 0, 0, 0, 0])
        # A wins the momentum tie; B wins pullback inside {A, B}. Unknown B is not replaced.
        second = week('2022-01-14', [.01, .05, .02, .09, 0, 0, 0, 0, 0, 0],
                      [5, 9, 8, 6, 0, 0, 0, 0, 0, 0])
        out = evaluate(pd.concat([first, second]), min_eligible=10)
        self.assertAlmostEqual(out.momentum.iloc[0], .03)
        self.assertTrue(np.isnan(out.momentum_pullback.iloc[0]))
        self.assertEqual(out.momentum_pullback_missing.iloc[0], 1)
        self.assertAlmostEqual(out.delta_loss_scenario.iloc[0], -1.03)
        self.assertAlmostEqual(out.paired_delta.iloc[1], 0)
        self.assertEqual(out.momentum_turnover.iloc[1], 2)
        self.assertEqual(out.momentum_pullback_turnover.iloc[1], 0)
        summary = summarize(out)['final']
        self.assertEqual((summary['weeks'], summary['paired_weeks']), (2, 1))
        self.assertAlmostEqual(summary['delta_at_5bp_per_side']['mean'], .001)
        self.assertFalse(summary['advance'])


if __name__ == '__main__':
    unittest.main()
