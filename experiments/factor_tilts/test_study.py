"""Offline tests for the S&P 500 tilts: membership, eligibility, ranking, execution timing and the 2014 cut."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from backtest.engine import run
from backtest.validation import lookahead
from experiments.factor_tilts import study

DAYS = pd.bdate_range('2001-01-01', periods=320)
DECISION = DAYS[DAYS.to_period('M') == DAYS[-1].to_period('M') - 1][-1]   # last month-end in the sample


def walk(columns, seed=1, drift=0.0003, scale=0.01, days=DAYS):
    rng = np.random.default_rng(seed)
    steps = rng.normal(drift, scale, (len(days), len(columns)))
    return pd.DataFrame(100 * np.exp(np.cumsum(steps, axis=0)), index=days, columns=list(columns))


def members(close, value=True):
    return pd.DataFrame(value, index=close.index, columns=close.columns)


def held(signal, top, close, member):
    weights = study.Tilt(signal, top, member).weights(study.book(close))
    return weights.loc[DECISION].loc[lambda w: w > 0]


class Universe(unittest.TestCase):
    def test_only_members_on_the_decision_date(self):
        close = walk('ABC')
        close['C'] *= np.linspace(1, 3, len(DAYS))           # the strongest momentum
        member = members(close)
        member.loc[:DECISION, 'C'] = False                    # joins the session after the decision
        self.assertNotIn('C', held('mom', 1, close, member))
        self.assertNotIn('C', held('ew', 0, close, member))
        member.loc[DECISION, 'C'] = True
        self.assertEqual(list(held('mom', 1, close, member).index), ['C'])

    def test_ranked_arms_need_a_year_of_history_and_ew_does_not(self):
        close = walk('AB')
        close.loc[:DAYS[-150], 'B'] = np.nan                  # listed 150 sessions before the end
        self.assertEqual(list(held('mom', 2, close, members(close)).index), ['A'])
        self.assertEqual(list(held('lowvol', 2, close, members(close)).index), ['A'])
        np.testing.assert_allclose(held('ew', 0, close, members(close)).to_numpy(), [0.5, 0.5])

    def test_momentum_closes_may_be_five_sessions_old(self):
        close = walk('ABC')
        at = DAYS.get_loc(DECISION)
        close.iloc[at - 25:at - 20, 0] = np.nan              # A: 5 missing sessions up to t-21
        close.iloc[at - 26:at - 20, 1] = np.nan              # B: 6 missing sessions
        momentum, _ = study.signals(close)
        self.assertTrue(np.isfinite(momentum.loc[DECISION, 'A']))
        self.assertTrue(np.isnan(momentum.loc[DECISION, 'B']))
        self.assertEqual(sorted(held('mom', 3, close, members(close)).index), ['A', 'C'])

    def test_volatility_needs_200_returns_between_consecutive_closes(self):
        close = walk('AB')
        at = DAYS.get_loc(DECISION)
        close.iloc[at - 251:at:2, 1] = np.nan                 # B: closes every other session, one at t
        _, volatility = study.signals(close)
        self.assertTrue(np.isfinite(close.loc[DECISION, 'B']))
        self.assertTrue(np.isnan(volatility.loc[DECISION, 'B']))
        self.assertEqual(list(held('lowvol', 2, close, members(close)).index), ['A'])


class Ranking(unittest.TestCase):
    def test_ties_go_to_the_first_ticker(self):
        close = walk('A')
        close['B'] = close['A']
        for signal in ('mom', 'lowvol', 'combo'):
            self.assertEqual(list(held(signal, 1, close, members(close)).index), ['A'], signal)

    def test_combo_averages_the_two_percentile_ranks(self):
        x = walk('X', seed=2, drift=0.004, scale=0.03)       # strongest momentum, most volatile
        y = walk('Y', seed=3, drift=0.001, scale=0.002)      # middle momentum, calmest
        z = walk('Z', seed=4, drift=-0.002, scale=0.01)      # weakest momentum, in between
        close = pd.concat([x, y, z], axis=1)
        momentum, volatility = (s.loc[DECISION] for s in study.signals(close))
        self.assertTrue(momentum.X > momentum.Y > momentum.Z)
        self.assertTrue(volatility.Y < volatility.Z < volatility.X)
        member = members(close)
        self.assertEqual(list(held('mom', 1, close, member).index), ['X'])
        self.assertEqual(list(held('lowvol', 1, close, member).index), ['Y'])
        self.assertEqual(list(held('combo', 1, close, member).index), ['Y'])   # (2/3 + 1) / 2 beats X's (1 + 1/3) / 2

    def test_decisions_ignore_later_prices(self):
        close = walk('ABCDEF', seed=5, scale=0.02)
        member = members(close)
        member.iloc[::40, 2] = False
        for signal, top in (('ew', 0), ('mom', 2), ('lowvol', 2), ('combo', 2)):
            mismatches = lookahead(study.Tilt(signal, top, member), study.book(close), cutoffs=6)
            self.assertTrue(mismatches.empty, signal)


class Execution(unittest.TestCase):
    def test_month_end_decision_trades_at_the_next_close_with_costs(self):
        close = walk('AB')
        panel = study.book(close)
        weights = study.decisions(study.Tilt('ew', 0, members(close)), panel)
        result = run(panel, weights, study.execution(5.0), start=DECISION + pd.offsets.BDay(1))
        first = result.trades.loc[result.trades.day == result.trades.day.min()]
        self.assertEqual(first.day.iloc[0], DECISION + pd.offsets.BDay(1))
        np.testing.assert_allclose(first.price.to_numpy(), close.loc[first.day.iloc[0], first.symbol].to_numpy())
        np.testing.assert_allclose(first.cost.sum(), 5e-4 * study.CAPITAL, rtol=1e-3)
        self.assertAlmostEqual(result.returns.iloc[0], -5e-4, places=6)  # bought at that close, paid 5 bp


class Inputs(unittest.TestCase):
    def test_development_load_reads_nothing_after_2014(self):
        days = pd.bdate_range('2013-06-03', '2015-03-31')
        close = walk(['AAA', 'BBB', 'SPY'], days=days)
        prices = close.stack().rename('adj_close').rename_axis(['date', 'ticker']).reset_index()
        prices['volume'] = 1e6
        roster = pd.DataFrame({'date': [days[0], days[0]], 'ticker': ['AAA', 'BBB']})
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)
            prices.to_parquet(archive / 'prices.parquet')
            roster.to_parquet(archive / 'members.parquet')
            pd.DataFrame(columns=['date', 'ticker']).to_csv(archive / 'no_trade_days.csv', index=False)
            irx = pd.Series(1.0, index=days)
            data = study.load(archive, irx.loc[:study.DEV_END], until=study.DEV_END)
        self.assertEqual(data.panel.days[-1], study.DEV_END)
        self.assertEqual(data.spy.index[-1], study.DEV_END)
        self.assertEqual(list(data.panel.symbols), ['AAA', 'BBB'])
        self.assertTrue(data.member.to_numpy().all())
        np.testing.assert_allclose(data.panel.close.loc[study.DEV_END].to_numpy(),
                                   close.loc[study.DEV_END, ['AAA', 'BBB']].to_numpy())


if __name__ == '__main__':
    unittest.main()
