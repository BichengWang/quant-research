"""Offline tests for the Turtle replay: N, fills, adds, the System 1 skip rule, limits and sizing."""

import unittest
from dataclasses import replace

import numpy as np
import pandas as pd

from experiments.turtle import study

FLAT = (100, 101, 99, 100)  # open, high, low, close: true range 2, so N settles at 2


def frame(rows, start='2007-01-01'):
    o, h, l, c = (np.array(column, dtype=float) for column in zip(*rows))
    return pd.DataFrame({'open': o, 'high': h, 'low': l, 'close': c, 'adj_close': c},
                        index=pd.bdate_range(start, periods=len(rows)))


def trend(start, step, days):
    """Closes moving `step` a session, each opening at the previous close with 1 point beyond either side."""
    rows, close = [], start
    for _ in range(days):
        o, close = close, close + step
        rows.append((o, max(o, close) + 1, min(o, close) - 1, close))
    return rows


def replay(rows_by_symbol, system, mode='stop', rate=0.0, risk=study.RISK, end=None):
    """Replay a named original system, or any `Rules`, with no costs from the first session."""
    rules = study.SYSTEMS[system] if isinstance(system, str) else system
    rules = replace(rules, risk=risk)
    bars = {symbol: frame(rows) for symbol, rows in rows_by_symbol.items()}
    calendar = next(iter(bars.values())).index
    rf = pd.Series(rate, index=calendar)
    return study.simulate(study.prepare(bars, calendar, rules.windows, rules.n_length), rf, rules, mode,
                          cost_bp=0.0, start=calendar[0], end=end)


class Parameters(unittest.TestCase):
    GAP = [FLAT] * 70 + [(110, 111, 109, 110), (106, 107, 105, 106)] + [(106, 107, 105, 106)] * 5

    def test_wider_add_and_stop_distances_change_the_trade(self):
        # Adds wait for 110 + 1N = 112, above the session's high; the stop sits at 110 - 3N = 104,
        # below the next session's low, so the gap that stopped System 2 out leaves this one in.
        rules = study.Rules(entry=55, exit=20, add_n=1.0, stop_n=3.0)
        _, trades, audit = replay({'SPY': self.GAP}, rules)
        self.assertTrue(trades.empty)
        self.assertEqual(audit['open_positions'], {'SPY': 1})

    def test_long_only_rules_ignore_short_breakouts(self):
        rows = [FLAT] * 70 + trend(100, -1, 30)
        _, _, both = replay({'SPY': rows}, study.Rules(entry=55, exit=20))
        book, trades, none = replay({'SPY': rows}, study.Rules(entry=55, exit=20, shorts=False))
        self.assertEqual(both['open_positions'], {'SPY': -4})
        self.assertEqual((book.short_units.max(), len(trades), none['open_positions']), (0, 0, {}))

    def test_unit_cap_and_end_date(self):
        rows = [FLAT] * 70 + [(100.5, 131, 100.5, 130)] + [(130, 131, 129, 130)] * 10
        end = frame(rows).index[75]
        book, _, audit = replay({'SPY': rows}, study.Rules(entry=55, exit=20, max_units=2), end=end)
        self.assertEqual(audit['open_positions'], {'SPY': 2})
        self.assertEqual(book.index[-1], end)

    def test_skip_rule_needs_a_longer_failsafe(self):
        with self.assertRaises(ValueError):
            study.Rules(entry=55, exit=20, skip_after_winner=True, failsafe=55)
        self.assertEqual(study.SYSTEMS['system1'].windows, (10, 20, 55))


class Volatility(unittest.TestCase):
    def test_wilder_n_and_true_range_across_a_gap(self):
        rows = [FLAT] * 20 + [(110, 111, 109, 110)] + [FLAT]
        ind = study.indicators(frame(rows))
        # The gap session's true range runs from the previous close (100) to its high (111).
        self.assertAlmostEqual(ind.n.iloc[20], 2.0)   # N through the previous session
        self.assertAlmostEqual(ind.n.iloc[21], (19 * 2 + 11) / 20)
        self.assertEqual(ind.hi20.iloc[20], 101)
        self.assertEqual(ind.hi20.iloc[21], 111)


class Fills(unittest.TestCase):
    def test_gap_entry_add_and_gap_stop(self):
        rows = [FLAT] * 70 + [(110, 111, 109, 110), (106, 107, 105, 106)] + [(106, 107, 105, 106)] * 5
        book, trades, audit = replay({'SPY': rows}, 'system2')
        # The gap opens above the 55-session high (101): buy at the open, add at 110 + N/2 = 111,
        # move the stop to 111 - 2N = 107, then sell at the next open, which gaps below the stop.
        trade = trades.iloc[0]
        self.assertEqual((trade.entry_price, trade.units, trade.exit_price, trade.reason), (110, 2, 106, 'stop'))
        shares = 0.01 * 1_000_000 / 2
        self.assertAlmostEqual(trade.pnl, shares * (106 - 110) + shares * (106 - 111))
        self.assertAlmostEqual(trade.r_multiple, -2.25)
        self.assertAlmostEqual(book.equity.iloc[-1], 1_000_000 + trade.pnl)
        self.assertEqual(audit['open_positions'], {})

    def test_close_confirmed_buys_the_next_open(self):
        rows = [FLAT] * 70 + [(110, 111, 109, 110), (106, 107, 105, 106)] + [(106, 107, 105, 106)] * 5
        book, trades, audit = replay({'SPY': rows}, 'system2', mode='close')
        self.assertEqual(book.long_units.iloc[70], 0)
        self.assertEqual(book.long_units.iloc[71], 1)  # one unit at 106: no add on the entry open
        self.assertAlmostEqual(book.equity.iloc[71], 1_000_000)
        self.assertTrue(trades.empty)
        self.assertEqual(audit['open_positions'], {'SPY': 1})

    def test_unit_added_and_stopped_in_one_session(self):
        rows = [FLAT] * 70 + [(100, 103.5, 99, 99.5)] + [FLAT] * 3
        _, trades, audit = replay({'SPY': rows}, 'system2')
        # Bought at 101, added at 102 and 103, stop 99: the bar cannot say whether the low came later.
        self.assertEqual((trades.iloc[0].units, trades.iloc[0].exit_price), (3, 99))
        self.assertEqual(audit['same_session_stops'], 1)


class SkipRule(unittest.TestCase):
    def test_skips_after_a_winner_and_enters_on_the_55_session_breakout(self):
        rows = [FLAT] * 70 + trend(100, 1, 20) + trend(120, -1, 15)
        level = rows[-1][3]
        rows += [(level, level + 1, level - 1, level)] * 30 + trend(level, 1, 30)
        book, trades, audit = replay({'SPY': rows}, 'system1')

        self.assertEqual(len(trades), 1)
        first = trades.iloc[0]
        self.assertEqual(first.entry_day, book.index[70].date().isoformat())
        self.assertGreater(first.exit_price, first.entry_price)  # a winner, so the next breakout is skipped

        high = pd.Series([r[1] for r in rows])
        second_rise = 70 + 20 + 15 + 30
        later = high.index >= second_rise
        day20 = high.index[later & (high > high.rolling(20).max().shift(1))][0]
        day55 = high.index[later & (high > high.rolling(55).max().shift(1))][0]
        self.assertLess(day20, day55)
        self.assertEqual(book.long_units.iloc[day20], 0)
        self.assertEqual(book.long_units.iloc[day55 - 1], 0)
        self.assertGreater(book.long_units.iloc[day55], 0)
        # Also skipped: the short breakout on the session the long exited, which followed that winner.
        # Its hypothetical short then won too, as the flat stretch held below its entry.
        self.assertEqual(audit['skipped_breakouts'], 2)
        self.assertEqual(book.short_units.max(), 0)


class Limits(unittest.TestCase):
    def test_sector_complex_and_direction_caps_in_table_order(self):
        rows = [FLAT] * 70 + [(100.5, 131, 100.5, 130)] + [(130, 131, 129, 130)] * 10
        symbols = ('SPY', 'QQQ', 'IWM', 'EFA', 'EEM', 'EWJ', 'TLT', 'IEF')
        book, trades, audit = replay({s: rows for s in symbols}, 'system2')
        # US equity stops at 6 units, equities at 10, all longs at 12.
        self.assertEqual(audit['open_positions'], {'SPY': 4, 'QQQ': 2, 'EFA': 4, 'TLT': 2})
        self.assertEqual(book.long_units.max(), 12)
        self.assertTrue(trades.empty)


class Accounting(unittest.TestCase):
    def test_sizing_account_steps_down_20_percent_per_10_percent_loss(self):
        for equity, expected in ((1.2, 1.0), (1.0, 1.0), (0.95, 1.0), (0.9, 0.8), (0.85, 0.8), (0.8, 0.64),
                                 (0.7, 0.512)):
            self.assertAlmostEqual(study.sizing_account(equity * 1e6, 1e6), expected * 1e6)

    def test_idle_cash_earns_the_t_bill(self):
        book, trades, _ = replay({'SPY': [FLAT] * 100}, 'system1', rate=1e-4)
        self.assertTrue(trades.empty)
        self.assertAlmostEqual(book.equity.iloc[-1], 1_000_000 * 1.0001 ** 100, places=6)

    def test_a_wiped_out_account_stops_at_zero(self):
        rows = [FLAT] * 70 + [(110, 111, 109, 110), (50, 51, 49, 50)] + [(50, 51, 49, 50)] * 3
        book, _, audit = replay({'SPY': rows}, 'system2', risk=0.5)  # two units worth 55 times the account
        self.assertEqual(audit['ruined'], book.index[71].date().isoformat())
        self.assertLess(audit['deficit'], 0)
        self.assertTrue(book.equity.iloc[71:].eq(0).all())
        returns = study.excess(book.equity, pd.Series(0.0, index=book.index), 1_000_000)
        self.assertAlmostEqual(returns.iloc[71], -1)
        self.assertTrue(returns.iloc[72:].isna().all())


class FuturePrices(unittest.TestCase):
    """No fill, mark or decision up to a session may change when later prices change."""

    def test_replay_is_invariant_to_later_prices(self):
        rng = np.random.default_rng(3)
        days, cut = 400, 250
        markets = {}
        for symbol in ('SPY', 'TLT', 'GLD', 'FXE'):
            close = 100 * np.exp(np.cumsum(rng.normal(0, 0.015, days)))
            opens = np.r_[100, close[:-1]] * np.exp(rng.normal(0, 0.004, days))
            spread = rng.uniform(0.002, 0.015, days)
            markets[symbol] = [(o, max(o, c) * (1 + s), min(o, c) * (1 - s), c)
                               for o, c, s in zip(opens, close, spread)]
        shock = np.exp(rng.normal(0, 0.05, days - cut - 1))
        moved = {s: rows[:cut + 1] + [tuple(x * k for x in r) for r, k in zip(rows[cut + 1:], shock)]
                 for s, rows in markets.items()}
        for system in study.SYSTEMS:
            for mode in ('stop', 'close'):
                with self.subTest(system=system, mode=mode):
                    before, _, _ = replay(markets, system, mode)
                    after, _, _ = replay(moved, system, mode)
                    pd.testing.assert_frame_equal(before.iloc[:cut + 1], after.iloc[:cut + 1])
                    self.assertFalse(before.equity.iloc[cut + 1:].equals(after.equity.iloc[cut + 1:]))


if __name__ == '__main__':
    unittest.main()
