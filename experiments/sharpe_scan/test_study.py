"""Offline tests for the Sharpe-scan rules, accounting and statistics."""

import unittest

import numpy as np
import pandas as pd

from experiments.sharpe_scan import study


def ohlc(calendar, seed):
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, len(calendar))))
    high = close * (1 + rng.uniform(0, 0.01, len(calendar)))
    low = close * (1 - rng.uniform(0, 0.01, len(calendar)))
    return pd.DataFrame({'open': close, 'high': high, 'low': low, 'close': close, 'adj_close': close},
                        index=calendar)


def perturb_after(frame, cut, seed):
    """Scale every price after `cut` by an independent random factor per column."""
    frame = frame.copy()
    later = frame.index > cut
    shock = np.exp(np.random.default_rng(seed).normal(0, 0.05, (later.sum(), frame.shape[1])))
    frame.loc[later] = frame.loc[later].to_numpy() * shock
    return frame


class FuturePriceInvariance(unittest.TestCase):
    """No rule's decision at a close may change when later prices change."""

    def setUp(self):
        self.calendar = pd.bdate_range('2001-01-01', '2004-12-31')
        self.cut = self.calendar[700]

    def assert_same_until_cut(self, build):
        cut = self.cut
        before = build(lambda frame, seed: frame)
        after = build(lambda frame, seed: perturb_after(frame, cut, seed))
        pd.testing.assert_frame_equal(pd.DataFrame(before).loc[:cut], pd.DataFrame(after).loc[:cut])
        self.assertFalse(pd.DataFrame(before).loc[cut:].equals(pd.DataFrame(after).loc[cut:]))

    def test_ibs(self):
        bars = {s: ohlc(self.calendar, i) for i, s in enumerate(study.IBS_ETFS)}
        self.assert_same_until_cut(lambda change: study.ibs_weights(
            {s: change(b, i) for i, (s, b) in enumerate(bars.items())}, self.calendar))

    def test_rsi2(self):
        adj = ohlc(self.calendar, 7)[['adj_close']]
        self.assert_same_until_cut(lambda change: study.rsi2_weights(change(adj, 1).adj_close))

    def test_tsmom(self):
        adj = pd.DataFrame({s: ohlc(self.calendar, i).adj_close for i, s in enumerate(study.TSMOM_ETFS)})
        self.assert_same_until_cut(lambda change: study.tsmom_weights(change(adj, 3), self.calendar))

    def test_vrp(self):
        levels = pd.DataFrame({'vix': ohlc(self.calendar, 1).close / 5, 'vix3m': ohlc(self.calendar, 2).close / 5})
        available = pd.Series(True, index=self.calendar)
        def build(change):
            moved = change(levels, 4)
            return study.vrp_weights(moved.vix, moved.vix3m * 1.02, available)
        self.assert_same_until_cut(build)


class Rules(unittest.TestCase):
    def test_turn_of_month_uses_exchange_sessions(self):
        days = pd.DatetimeIndex(['2024-12-26', '2024-12-27', '2024-12-30', '2024-12-31', '2025-01-02',
                                 '2025-01-03', '2025-01-06', '2025-01-07', '2025-01-08', '2025-01-10',
                                 '2025-01-13', '2025-01-29', '2025-01-30', '2025-01-31', '2025-02-03'])
        held = study.tom_weights(days)
        # Long from the Dec 30 close (second-to-last session) to the Jan 6 close (third session).
        self.assertEqual(held[held.eq(1)].index.strftime('%m-%d').tolist(),
                         ['12-30', '12-31', '01-02', '01-03', '01-30', '01-31', '02-03'])
        # December is the data's first month, so its opening sessions are unknown and not flagged.
        self.assertEqual(held.loc['2024-12-26'], 0)
        self.assertEqual(held.loc['2025-01-29'], 0)

    def test_tsmom_rebalances_only_at_month_end(self):
        calendar = pd.bdate_range('2001-01-01', '2003-06-30')
        rising = pd.Series(np.linspace(100, 200, len(calendar)), index=calendar)
        adj = pd.DataFrame({'A': rising * (1 + 0.01 * np.sin(np.arange(len(calendar)))), 'B': rising[::-1].values})
        weights = study.tsmom_weights(adj, calendar)
        changes = weights.dropna().diff().abs().sum(axis=1).gt(0)
        month_ends = pd.Series(calendar, index=calendar).groupby(calendar.to_period('M')).max()
        self.assertTrue(set(changes[changes].index) <= set(month_ends))
        self.assertTrue((weights.dropna().A > 0).all() and (weights.dropna().B < 0).all())


class Accounting(unittest.TestCase):
    def test_returns_costs_and_start(self):
        days = pd.bdate_range('2020-01-06', periods=5)
        weights = pd.DataFrame({'X': [np.nan, 1, 1, 0, 0]}, index=days)
        returns = pd.DataFrame({'X': [np.nan, 0.01, 0.02, 0.03, 0.04]}, index=days)
        rf = pd.Series(0.0001, index=days)
        book = study.weighted(weights, returns, rf, 2.0)
        self.assertTrue(book.iloc[:2].isna().all().all())
        np.testing.assert_allclose(book.gross.iloc[2:], [0.02 - 0.0001, 0.03 - 0.0001, 0])
        np.testing.assert_allclose(book.cost.iloc[2:], [2e-4, 0, 2e-4])
        np.testing.assert_allclose(book.exposure.iloc[2:], [1, 1, 0])

    def test_position_across_missing_return_is_rejected(self):
        days = pd.bdate_range('2020-01-06', periods=3)
        with self.assertRaises(ValueError):
            study.weighted(pd.DataFrame({'X': [1.0, 1, 1]}, index=days),
                           pd.DataFrame({'X': [np.nan, np.nan, 0.01]}, index=days), pd.Series(0.0, index=days), 2)

    def test_bitcoin_weekend_compounds_into_monday(self):
        days = pd.date_range('2020-01-01', periods=70, freq='D')
        prices = pd.Series(100 * 1.01 ** np.arange(70), index=days)
        btc = pd.DataFrame({'adj_close': prices})
        sessions = pd.bdate_range('2020-02-20', '2020-03-10')
        irx = pd.Series(0.0, index=sessions)
        book = study.btc_sessions(btc, irx, sessions)
        friday, monday = pd.Timestamp('2020-02-28'), pd.Timestamp('2020-03-02')
        self.assertAlmostEqual(book.gross[friday], 0.01)
        self.assertAlmostEqual(book.gross[monday], 1.01 ** 3 - 1)
        self.assertEqual(book.cost.loc[sessions[1]:].sum(), 0)  # already long; no trades


class Reversal(unittest.TestCase):
    def test_deciles_membership_ties_and_delisting(self):
        calendar = pd.bdate_range('2020-12-28', '2021-01-29')
        tickers = [f'T{i:02d}' for i in range(22)]
        rows = []
        for i, ticker in enumerate(tickers):
            for j, day in enumerate(calendar):
                if ticker == 'T00' and day > pd.Timestamp('2021-01-12'):
                    continue  # delisted after its first week in the book
                drift = {0: -0.03, 1: -0.03, 21: 0.05}.get(i, 0.001 * i)
                rows.append((day, ticker, 50 * (1 + drift) ** j, 1000.0))
        prices = pd.DataFrame(rows, columns=['date', 'ticker', 'adj_close', 'volume'])
        # T21 is not a member until the second roster, so the first week ranks 21 names (k = 2).
        members = pd.DataFrame({'date': [pd.Timestamp('2021-01-01')] * 21 + [pd.Timestamp('2021-01-15')] * 20,
                                'ticker': tickers[:21] + tickers[2:22]})
        no_trade = pd.DataFrame({'date': pd.to_datetime([]), 'ticker': []})
        book, audit = study.reversal_book(prices, members, no_trade, calendar)
        first_week = pd.Timestamp('2021-01-11')  # day after the first decision (Fri Jan 8)
        held = book.loc[first_week]
        # T00 and T01 fell 3% a day and tie; both are the losers. T19 and T20 are the top risers.
        expected = (0.5 / 2) * (0.97 - 1) * 2 - (0.5 / 2) * ((1.019 - 1) + (1.02 - 1))
        self.assertAlmostEqual(held.gross, expected)
        self.assertGreater(audit['missing_position_share'], 0)
        self.assertAlmostEqual(book.cost.loc[first_week], 1.0 * 5 / 1e4)


class DeflatedSharpe(unittest.TestCase):
    def test_paper_example(self):
        # Bailey and López de Prado (2014): SR 2.5 over 1,250 daily returns, skew -3, kurtosis 10,
        # trial variance 0.5 (annualized, 250 days a year): DSR is about 0.90 at 100 trials, 0.9505 at 46.
        sr, variance = 2.5 / np.sqrt(250), 0.5 / 250
        self.assertAlmostEqual(study.deflated_sharpe(sr, variance, 46, 1250, -3, 10), 0.9505, places=3)
        self.assertAlmostEqual(study.deflated_sharpe(sr, variance, 100, 1250, -3, 10), 0.90, places=2)


if __name__ == '__main__':
    unittest.main()
