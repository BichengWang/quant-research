"""Offline tests for the TD9 scan: setup counting, no look-ahead, trade timing, pooled books and statistics."""

import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from experiments.td9_scan import study
from quant_research.market import Bar
from quant_research.td9 import signals_at_open


def walk(calendar, seed, columns):
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0002, 0.015, (len(calendar), len(columns)))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=calendar, columns=columns)


def universe(calendar, seed=1, columns=('A', 'B', 'C'), name='etf'):
    close = walk(calendar, seed, columns)
    spread = np.random.default_rng(seed + 1).uniform(0, 0.01, close.shape)
    return study.Universe(name, close, pd.Series(0.0001, index=calendar), high=close * (1 + spread),
                          low=close * (1 - spread), open=close.shift(1).bfill())


class Setups(unittest.TestCase):
    def test_streak(self):
        mask = np.array([1, 1, 0, 1, 1, 1, 0, 0, 1], bool)
        np.testing.assert_array_equal(study.streak(mask), [1, 2, 0, 1, 2, 3, 0, 0, 1])

    def engine(self, close, period):
        bars = [Bar(day.date(), p, p, p) for day, p in close.items()]
        return signals_at_open(bars, period)

    def test_matches_engine_daily_and_weekly(self):
        calendar = pd.bdate_range('1995-01-02', '2014-12-31')
        u = universe(calendar, seed=3, columns=('A',))
        with mock.patch.dict(study.TREND, {'daily': 1, 'weekly': 1}):
            panel = study.Panel(u)
            for period in ('daily', 'weekly'):
                ev = panel.events(period, 4, 9)
                ours = {(calendar[p + 1].date(), s) for p, s in zip(ev.pos, ev.side) if p + 1 < len(calendar)}
                expected = set(self.engine(u.close['A'], period).items())
                self.assertTrue(len(expected) > 20)
                self.assertEqual(ours, expected)

    def test_equal_close_breaks_streak(self):
        close = np.arange(30, 0, -1, dtype=float)
        buy, sell = study.setups(close, 4, 9)
        self.assertEqual(np.flatnonzero(buy).tolist(), [12])   # first comparison at 4, ninth at 12
        self.assertFalse(sell.any())
        close[8] = close[4]                                     # a tie with the close 4 bars back
        buy, _ = study.setups(close, 4, 9)
        self.assertEqual(np.flatnonzero(buy).tolist(), [17])

    def test_perfection(self):
        low = np.array([5, 5, 4, 3, 2.5, 2.9, 10, 9, 2.4, 9], float)
        high = low + 1
        perfect = study.perfected(True, high, low)
        self.assertTrue(perfect[8])       # min(2.4, 9) is at or below min(10, 2.9)
        self.assertFalse(perfect[7])      # min(9, 10) is above min(2.9, 2.5)


class NoLookAhead(unittest.TestCase):
    def test_events_ignore_later_prices(self):
        calendar = pd.bdate_range('2000-01-03', '2004-12-31')
        cut = calendar[900]
        base = universe(calendar, seed=5)
        later = calendar > cut
        shocked = study.Universe(**{**base.__dict__})
        shocked.close = base.close.copy()
        shocked.close.loc[later] *= np.exp(np.random.default_rng(9).normal(0, 0.05, (later.sum(), 3)))
        shocked.high, shocked.low = shocked.close * 1.01, shocked.close * 0.99
        base.high, base.low = base.close * 1.01, base.close * 0.99
        for bars in ('daily', 'weekly'):
            a, b = study.Panel(base).events(bars, 4, 9), study.Panel(shocked).events(bars, 4, 9)
            a = a.loc[calendar[a.pos] <= cut].reset_index(drop=True)
            b = b.loc[calendar[b.pos] <= cut].reset_index(drop=True)
            pd.testing.assert_frame_equal(a, b)

    def test_development_load_stops_at_2014(self):
        calendar = pd.bdate_range('1993-01-04', '2016-06-30')
        with tempfile.TemporaryDirectory() as raw:
            for symbol in study.INPUTS:
                close = 100 + np.arange(len(calendar)) * 0.01
                pd.DataFrame({'date': calendar.date, 'open': close, 'high': close, 'low': close, 'close': close,
                              'adj_close': close}).to_csv(Path(raw) / f"{symbol.replace('^', '')}.csv", index=False)
            u, bars = study.load_etfs(Path(raw), until=study.DEV_END)
            self.assertLessEqual(u.close.index[-1], study.DEV_END)
            self.assertTrue(all(frame.index[-1] <= study.DEV_END for frame in bars.values()))

    def test_development_refuses_later_prices(self):
        u = universe(pd.bdate_range('2013-01-01', '2015-03-31'))
        with self.assertRaises(ValueError):
            study.develop({'etf': study.Panel(u)})


class Trades(unittest.TestCase):
    def setUp(self):
        # Monday 2010-01-18 is a holiday: the week's first session is Tuesday.
        self.calendar = pd.bdate_range('2009-06-01', '2010-03-31').drop(pd.Timestamp('2010-01-18'))
        self.panel = study.Panel(universe(self.calendar, columns=('A',)))

    def events(self, positions):
        return pd.DataFrame({'col': 0, 'pos': positions, 'side': 'buy', 'up': True, 'perfected': False})

    def test_weekly_exit_is_first_session_h_weeks_later(self):
        friday = self.calendar.get_loc(pd.Timestamp('2010-01-01'))
        rule = study.Rule('etf', 'weekly', 'buy', 'any', 'any', 2)
        self.panel._events[('weekly', 4, 9)] = self.events([friday])
        col, entry, exit_ = self.panel.trades(rule)
        self.assertEqual(self.calendar[entry[0]], pd.Timestamp('2010-01-04'))
        self.assertEqual(self.calendar[exit_[0]], pd.Timestamp('2010-01-19'))
        held = self.panel.held(rule)[0][:, 0]
        self.assertEqual(self.calendar[held].min(), pd.Timestamp('2010-01-05'))
        self.assertEqual(self.calendar[held].max(), pd.Timestamp('2010-01-19'))
        _, late_entry, late_exit = self.panel.trades(rule, late=1)
        self.assertEqual(self.calendar[late_entry[0]], pd.Timestamp('2010-01-05'))
        self.assertEqual(self.calendar[late_exit[0]], pd.Timestamp('2010-01-20'))

    def test_new_signal_extends_trade(self):
        rule = study.Rule('etf', 'daily', 'buy', 'any', 'any', 3)
        self.panel._events[('daily', 4, 9)] = self.events([100, 102])
        held = self.panel.held(rule)[0][:, 0]
        self.assertEqual(np.flatnonzero(held).tolist(), [102, 103, 104, 105, 106])

    def test_filters(self):
        ev = pd.DataFrame({'col': 0, 'pos': [10, 20, 30, 40], 'side': ['buy', 'buy', 'sell', 'buy'],
                           'up': [True, False, True, True], 'perfected': [True, True, False, False]})
        self.panel._events[('daily', 4, 9)] = ev
        pick = lambda **k: self.panel.trades(study.Rule('etf', 'daily', **({'side': 'buy', 'trend': 'any',
                                                                             'perfection': 'any', 'hold': 3} | k)))[1]
        self.assertEqual(pick().tolist(), [11, 21, 41])
        self.assertEqual(pick(trend='up').tolist(), [11, 41])
        self.assertEqual(pick(trend='down', perfection='perfected').tolist(), [21])
        self.assertEqual(pick(side='sell').tolist(), [31])


class Books(unittest.TestCase):
    def test_pooled_weights_and_costs(self):
        held = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 1], [0, 1, 1]], bool)
        excess = np.full((4, 3), 0.01)
        book = study.pooled(held, excess, slots=2, cost=0.001)
        np.testing.assert_allclose(book.exposure, [0, 0.5, 1, 1])
        turnover = [0, 0.5, abs(1 / 3 - 0.5) + 2 / 3, 1 / 3 + 1 / 6 + 1 / 6]
        np.testing.assert_allclose(book.turnover, turnover)
        np.testing.assert_allclose(book.net, book.exposure * 0.01 - np.array(turnover) * 0.001)

    def test_eligibility_uses_previous_membership(self):
        calendar = pd.bdate_range('2010-01-04', periods=6)
        u = universe(calendar, columns=('A', 'B'), name='stock')
        u.member = pd.DataFrame({'A': [True] * 6, 'B': [False, False, True, True, True, True]}, index=calendar)
        panel = study.Panel(u)
        self.assertEqual(panel.eligible[:, 1].tolist(), [False, False, False, True, True, True])
        self.assertEqual(panel.eligible[:, 0].tolist(), [False, True, True, True, True, True])


class Statistics(unittest.TestCase):
    def test_alpha_and_bootstrap(self):
        rng = np.random.default_rng(0)
        b = rng.normal(0.0004, 0.01, 5000)
        s = 0.0002 + 0.5 * b + rng.normal(0, 0.002, 5000)
        alpha, beta = study.alpha_beta(s, b)
        self.assertAlmostEqual(beta, 0.5, delta=0.02)
        self.assertAlmostEqual(alpha, 0.0002 * 252, delta=0.01)
        low, high = study.bootstrap_alpha(s, b)
        self.assertLess(low, 0.0504)
        self.assertGreater(high, 0.0504)
        self.assertGreater(low, 0)


class EndToEnd(unittest.TestCase):
    def test_development_freezes_references(self):
        calendar = pd.bdate_range('1993-01-04', '2014-12-31')
        etf = universe(calendar, seed=11)
        stock = universe(calendar, seed=12, columns=('S1', 'S2', 'S3', 'S4'), name='stock')
        stock.high = stock.low = stock.open = None
        stock.member = pd.DataFrame(True, index=calendar, columns=stock.close.columns)
        quick = study.bootstrap_alpha
        with mock.patch.object(study, 'bootstrap_alpha', lambda s, b: quick(s, b, draws=50)):
            table, frozen, edges = study.develop({'etf': study.Panel(etf), 'stock': study.Panel(stock)})
        self.assertEqual(len(table), len(study.grid('etf')) + len(study.grid('stock')))
        references = {f['key'] for f in frozen if f['role'] == 'reference'} | {
            f['key'] for f in frozen if f['role'] == 'candidate'}
        for name in ('etf', 'stock'):
            for rule in study.references(name):
                self.assertIn(rule.key, references)
        self.assertTrue(set(edges.rule) == {f['key'] for f in frozen})
        self.assertTrue(all(f['stable'] for f in frozen if f['role'] == 'candidate'))


class PreNinetyFive(unittest.TestCase):
    """The index signal test finds a planted move after setups and its sign."""

    def index(self, after):
        calendar = pd.bdate_range('1950-01-02', '1992-12-31')
        cycle = [-0.02] * 13 + [after] * 9 + list(np.random.default_rng(3).normal(0.002, 0.01, 30))
        weekly = np.resize(cycle, len(calendar) // 5 + 1)
        daily = np.repeat(weekly / 5, 5)[:len(calendar)]
        close = pd.DataFrame({'^GSPC': 100 * np.exp(np.cumsum(daily))}, index=calendar)
        return study.Panel(study.Universe('index', close, pd.Series(0.0, index=calendar)))

    def test_planted_rally_passes_and_crash_fails(self):
        rally = study.index_signal(self.index(0.02), draws=500)
        self.assertGreater(rally['events'], 30)
        self.assertGreater(rally['mean_excess'], 0)
        self.assertLess(rally['p_value'], 0.05)
        crash = study.index_signal(self.index(-0.02), draws=500)
        self.assertLess(crash['mean_excess'], 0)
        self.assertGreater(crash['p_value'], 0.95)
        overlay = study.index_overlay(self.index(0.02))
        self.assertGreater(overlay['alpha'], 0)


if __name__ == '__main__':
    unittest.main()
