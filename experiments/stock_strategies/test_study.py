"""Offline tests for the stock-market strategies' rules and timing."""

import unittest

import numpy as np
import pandas as pd

from experiments.sharpe_scan.study import bootstrap_draws
from experiments.stock_strategies import study


def trades(rows):
    """rows: (owner, issuer, symbol, traded, filed, buy)."""
    frame = pd.DataFrame(rows, columns=['owner', 'issuer', 'symbol', 'traded', 'filed', 'buy'])
    frame['traded'] = pd.to_datetime(frame.traded)
    frame['filed'] = pd.to_datetime(frame.filed)
    return frame


class Classification(unittest.TestCase):

    def setUp(self):
        self.trades = trades([
            ('a', 'x', 'X', '2010-03-05', '2010-03-08', False),    # March every year: routine
            ('a', 'x', 'X', '2011-03-07', '2011-03-08', False),
            ('a', 'x', 'X', '2012-03-09', '2012-03-12', False),
            ('a', 'x', 'X', '2013-03-04', '2013-03-05', True),
            ('b', 'x', 'X', '2010-03-05', '2010-03-08', True),     # a different month each year: opportunistic
            ('b', 'x', 'X', '2011-06-07', '2011-06-08', True),
            ('b', 'x', 'X', '2012-09-10', '2012-09-11', False),
            ('c', 'x', 'X', '2010-03-05', '2010-03-08', True),     # skips 2011: unclassified
            ('c', 'x', 'X', '2012-03-05', '2012-03-06', True),
            ('b', 'y', 'Y', '2012-01-05', '2012-01-06', True),     # the same owner at another issuer is separate
        ])

    def test_routine_opportunistic_and_unclassified(self):
        classes = study.classify(self.trades)
        self.assertFalse(classes.loc[('a|x', 2013)])
        self.assertTrue(classes.loc[('b|x', 2013)])
        self.assertNotIn(('c|x', 2013), classes.index)
        self.assertNotIn(('b|y', 2013), classes.index)
        self.assertFalse(classes.loc[('a|x', 2014)])                 # 2011-2013 March trades
        self.assertNotIn(('b|x', 2014), classes.index)              # no 2013 trade

    def test_impossible_dates_are_dropped(self):
        frame = trades([('a', 'x', 'X', '2012-03-05', '2012-03-06', True),
                        ('a', 'x', 'X', '1912-03-05', '2012-03-06', True),
                        ('a', 'x', 'X', '2012-04-05', '2012-03-06', True)])
        self.assertEqual(len(study.dated(frame)), 1)


class SymbolMatching(unittest.TestCase):

    def test_tokens(self):
        cases = {'CBS, CBS.A': {'CBS', 'CBS-A'}, 'NYSE: KRC': {'KRC'}, 'N/A': set(), 'BRK.B': {'BRK-B'},
                 '[USG]': {'USG'}, 'NWIN(OB)': {'NWIN'}, 'Z AND ZG': {'Z', 'ZG'}, 'wso; wsob': {'WSO', 'WSOB'}}
        for symbol, expected in cases.items():
            self.assertEqual(study.symbol_tokens(symbol), expected, symbol)

    def test_renamed_and_delisted_tickers(self):
        bases = study.roster_bases(['META', 'AAL-199702', 'BRK-B'])
        issuer_tokens = pd.Series({'1326801': {'FB', 'META'}})
        self.assertEqual(study.match('FB', '1326801', bases, issuer_tokens), {'META'})   # filed before the rename
        self.assertEqual(study.match('AAL', '6201', bases, issuer_tokens), {'AAL-199702'})
        self.assertEqual(study.match('BRK.B', '1067983', bases, issuer_tokens), {'BRK-B'})
        self.assertEqual(study.match('ZZZZ', '1', bases, issuer_tokens), set())


class InsiderBook(unittest.TestCase):

    def setUp(self):
        self.sessions = pd.bdate_range('2013-01-01', '2013-04-30')
        tickers = [f'S{i}' for i in range(12)]
        self.close = pd.DataFrame(100.0, index=self.sessions, columns=tickers)
        self.rosters = pd.Series({pd.Timestamp('2012-12-31'): tuple(tickers)})
        rows = []
        for i, ticker in enumerate(tickers):
            owner = f'o{i}'
            for year, month in ((2010, 1), (2011, 5), (2012, 9)):      # opportunistic by 2013
                rows.append((owner, ticker, ticker, f'{year}-{month:02d}-10', f'{year}-{month:02d}-11', True))
            buy = i < 6                                                 # S0-S5 buy, S6-S11 sell in February
            rows.append((owner, ticker, ticker, '2013-02-12', '2013-02-13', buy))
        for i in range(4):                                              # March: only four buyers
            rows.append((f'o{i}', f'S{i}', f'S{i}', '2013-03-12', '2013-03-13', True))
        for i in range(6, 12):
            rows.append((f'o{i}', f'S{i}', f'S{i}', '2013-03-12', '2013-03-13', False))
        self.trades = trades(rows)

    def test_legs_and_minimum(self):
        classes = study.classify(self.trades)
        weights, audit = study.insider_weights(self.trades, classes, self.close, self.rosters)
        february = weights.loc['2013-02-28']
        self.assertTrue(np.allclose(february[[f'S{i}' for i in range(6)]], 0.5 / 6))
        self.assertTrue(np.allclose(february[[f'S{i}' for i in range(6, 12)]], -0.5 / 6))
        self.assertTrue(weights.loc['2013-03-01':'2013-03-28'].equals(
            pd.DataFrame([february] * len(weights.loc['2013-03-01':'2013-03-28']),
                         index=weights.loc['2013-03-01':'2013-03-28'].index)))
        self.assertTrue(weights.loc['2013-03-29'].eq(0).all())      # four buyers: below the five-stock minimum
        self.assertTrue(weights.loc['2013-01-31'].eq(0).all())
        self.assertEqual(list(audit.held), [False, True, False, False])

    def test_routine_trades_do_not_count(self):
        extra = trades([('o0', 'S0', 'S0', f'{y}-02-10', f'{y}-02-11', True) for y in (2010, 2011, 2012)])
        routine = pd.concat([self.trades.loc[self.trades.owner != 'o0'], extra,
                             self.trades.loc[(self.trades.owner == 'o0') & (self.trades.filed >= '2013-01-01')]])
        weights, _ = study.insider_weights(routine, study.classify(routine), self.close, self.rosters)
        self.assertEqual(weights.loc['2013-02-28', 'S0'], 0.0)
        self.assertTrue(np.allclose(weights.loc['2013-02-28', ['S1', 'S2', 'S3', 'S4', 'S5']], 0.1))


class DividendMonths(unittest.TestCase):

    def test_predicted_and_other_payers(self):
        sessions = pd.bdate_range('2010-01-01', '2011-06-30')
        close = pd.DataFrame(50.0, index=sessions, columns=['A', 'B', 'C'])
        dividends = pd.DataFrame(0.0, index=sessions, columns=close.columns)
        for day in ('2010-01-15', '2010-04-15', '2010-07-15', '2010-10-15', '2011-01-14', '2011-04-15'):
            dividends.loc[day, 'A'] = 0.5                               # A pays in January, April, July, October
        for day in ('2010-02-12', '2010-05-14', '2010-08-13', '2010-11-15', '2011-02-15', '2011-05-13'):
            dividends.loc[day, 'C'] = 0.5                               # C pays a month later; B never pays
        rosters = pd.Series({pd.Timestamp('2009-12-31'): ('A', 'B', 'C')})
        weights = study.dividend_weights(dividends, close, rosters)
        self.assertTrue(weights.loc[:'2010-12-30'].isna().all().all())  # a year of dividend history first
        self.assertEqual(list(weights.loc['2010-12-31']), [0.5, 0.0, -0.5])   # January: A predicted, C another payer
        self.assertEqual(list(weights.loc['2011-01-31']), [-0.5, 0.0, 0.5])
        self.assertEqual(list(weights.loc['2011-02-28']), [0.0, 0.0, 0.0])  # March: nobody predicted, no book

    def test_later_dividends_do_not_move_earlier_weights(self):
        sessions = pd.bdate_range('2010-01-01', '2011-12-30')
        close = pd.DataFrame(50.0, index=sessions, columns=['A', 'B'])
        dividends = pd.DataFrame(0.0, index=sessions, columns=close.columns)
        dividends.loc[['2010-01-15', '2010-04-15', '2010-07-15', '2010-10-15'], 'A'] = 0.5
        dividends.loc[['2010-03-15', '2010-06-15', '2010-09-15', '2010-12-15'], 'B'] = 0.5
        rosters = pd.Series({pd.Timestamp('2009-12-31'): ('A', 'B')})
        moved = dividends.copy()
        moved.loc['2011-06-15', 'B'] = 0.7
        cut = pd.Timestamp('2011-06-14')
        pd.testing.assert_frame_equal(study.dividend_weights(dividends, close, rosters).loc[:cut],
                                      study.dividend_weights(moved, close, rosters).loc[:cut])


class Momentum(unittest.TestCase):

    def test_score_needs_three_closes(self):
        sessions = pd.bdate_range('2010-01-01', '2011-06-30')
        close = pd.DataFrame({'A': np.linspace(10, 20, len(sessions)), 'B': 10.0}, index=sessions)
        day = sessions[sessions.to_period('M') == '2011-03'][-1]
        at = sessions.get_loc(day)
        score = study.momentum_scores(close)
        self.assertAlmostEqual(score.loc['2011-03', 'A'], close.A.iloc[at - 21] / close.A.iloc[at - 252] - 1)
        close.iloc[at - 252, 1] = np.nan
        self.assertTrue(np.isnan(study.momentum_scores(close).loc['2011-03', 'B']))

    def test_scale_uses_only_past_returns(self):
        sessions = pd.bdate_range('2010-01-01', '2011-06-30')
        rng = np.random.default_rng(5)
        gross = pd.Series(rng.normal(0, 0.006, len(sessions)), index=sessions)
        weights = pd.DataFrame({'A': 0.5, 'B': -0.5}, index=sessions)
        scaled = study.managed(weights, gross)
        day = sessions[sessions.to_period('M') == '2010-12'][-1]
        at = sessions.get_loc(day)
        expected = 0.12 / np.sqrt(252 * (gross.iloc[at - 125:at + 1] ** 2).mean())
        self.assertAlmostEqual(scaled.loc[day, 'A'], 0.5 * expected)
        self.assertAlmostEqual(scaled.loc[sessions[at + 5], 'A'], 0.5 * expected)    # held until the next month-end
        self.assertTrue(scaled.loc[:sessions[124]].isna().all().all())               # fewer than 126 sessions
        later = gross.where(sessions <= day, gross * 3)
        pd.testing.assert_frame_equal(scaled.loc[:day], study.managed(weights, later).loc[:day])


class LeverageRotation(unittest.TestCase):

    def test_above_the_200_day_average(self):
        sessions = pd.bdate_range('2015-01-01', '2016-06-30')
        index = pd.Series(np.r_[np.full(250, 100.0), np.full(len(sessions) - 250, 90.0)], index=sessions)
        index.iloc[220:230] = 101.0
        available = pd.Series(sessions >= sessions[210], index=sessions)
        w = study.trend_weights(index, available)
        self.assertTrue(w.iloc[:210].isna().all())                    # before the fund exists
        self.assertEqual(w.iloc[225], 1.0)
        self.assertEqual(w.iloc[240], 0.0)                            # below the average the spike lifted
        self.assertEqual(w.iloc[-1], 0.0)


class PairedBootstrap(unittest.TestCase):

    def test_columns_move_together(self):
        rng = np.random.default_rng(2)
        x = rng.normal(0.0005, 0.01, (600, 2))
        both = bootstrap_draws(x)
        np.testing.assert_allclose(both[:, 0], bootstrap_draws(x[:, 0]))
        np.testing.assert_allclose(both[:, 1], bootstrap_draws(x[:, 1]))


if __name__ == '__main__':
    unittest.main()
