from dataclasses import dataclass
from math import comb
from unittest import TestCase

import numpy as np
import pandas as pd

from backtest.data import Panel
from backtest.strategies import (TD9, BuyAndHold, CrossSectionalMomentum, FixedWeights, InverseVolatility,
                                 TimeSeriesMomentum, TrendFilter, VolatilityTarget, decision_days, on)
from backtest.validation import (cpcv, deflated_sharpe, lookahead, min_track_record, pbo, probabilistic_sharpe,
                                 sharpe_interval, spa, walk_forward)
from tests.optimizer.synthetic import random_walk, sessions


def noise(sessions_, configs, seed, edge=None):
    """Daily returns with no edge; column 0 gets a mean of `edge` per session when given."""
    rng = np.random.default_rng(seed)
    m = rng.normal(0, 0.01, (sessions_, configs))
    if edge is not None:
        m[:, 0] += edge
    index = pd.bdate_range("2010-01-04", periods=sessions_)
    return pd.DataFrame(m, index=index, columns=[f"c{i}" for i in range(configs)])


class SharpeTests(TestCase):
    def test_min_track_record_inverts_the_probabilistic_sharpe(self):
        r = noise(1000, 1, 3, edge=0.0008)["c0"].to_numpy()
        confidence = probabilistic_sharpe(r, benchmark=0.5)
        self.assertGreater(confidence, 0.5)
        self.assertAlmostEqual(min_track_record(r, benchmark=0.5, confidence=confidence), len(r), places=6)
        self.assertEqual(min_track_record(r, benchmark=10.0), float("inf"))

    def test_deflation_lowers_the_probability_as_trials_grow(self):
        r = noise(1000, 1, 4, edge=0.0008)["c0"].to_numpy()
        trials = noise(1000, 50, 5).apply(lambda c: c.mean() / c.std() * np.sqrt(252)).tolist()
        few, many = deflated_sharpe(r, trials, 5)["dsr"], deflated_sharpe(r, trials, 500)["dsr"]
        self.assertLess(many, few)
        self.assertLess(few, probabilistic_sharpe(r))

    def test_bootstrap_interval_brackets_the_sample_sharpe(self):
        r = noise(1500, 1, 6, edge=0.0005)["c0"]
        out = sharpe_interval(r, reps=300)
        self.assertLess(out["low"], out["sharpe"])
        self.assertLess(out["sharpe"], out["high"])


class SelectionTests(TestCase):
    def test_pbo_is_high_for_noise_and_low_for_a_real_edge(self):
        self.assertGreater(pbo(noise(1600, 20, 1), splits=10)["pbo"], 0.2)
        real = pbo(noise(1600, 20, 2, edge=0.002), splits=10)
        self.assertEqual(real["splits"], comb(10, 5))
        self.assertLess(real["pbo"], 0.05)
        self.assertLess(real["probability_of_loss"], 0.05)

    def test_cpcv_stitches_every_path_and_picks_the_edge(self):
        out = cpcv(noise(1200, 8, 3, edge=0.002), folds=6, test_folds=2, purge=5, embargo=5)
        self.assertEqual(out["paths"], 5)
        self.assertEqual(sum(out["picks"].values()), comb(6, 2))
        self.assertEqual(max(out["picks"], key=out["picks"].get), "c0")
        self.assertGreater(min(out["path_sharpes"]), 1.0)

    def test_walk_forward_keeps_only_test_windows(self):
        returns = noise(1000, 5, 4, edge=0.002)
        out = walk_forward(returns, train=400, test=100)
        self.assertEqual(len(out["returns"]), 600)
        self.assertEqual(out["returns"].index[0], returns.index[400])
        self.assertEqual({w["pick"] for w in out["windows"]}, {"c0"})

    def test_spa_separates_a_real_edge_from_noise(self):
        benchmark = np.zeros(1500)
        self.assertLess(spa(benchmark, noise(1500, 10, 5, edge=0.002), reps=300)["consistent"], 0.05)
        self.assertGreater(spa(benchmark, noise(1500, 10, 6), reps=300)["consistent"], 0.05)


@dataclass(frozen=True)
class Peeks:
    """Holds whatever rises the next day: decisions use a close that has not happened yet."""
    def weights(self, panel):
        up = (panel.returns().shift(-1) > 0).astype(float) / len(panel.symbols)
        return on(up, decision_days(panel.days, "week"))


@dataclass(frozen=True)
class CenteredTrend:
    """A centered moving average, a common accidental leak."""
    def weights(self, panel):
        price = panel.adjusted_close
        above = (price > price.rolling(21, center=True).mean()).astype(float)
        return on(above / len(panel.symbols), decision_days(panel.days, "month"))


class LookaheadTests(TestCase):
    @classmethod
    def setUpClass(cls):
        days = sessions(900)
        cls.panel = Panel.from_bars({s: random_walk(days, seed) for s, seed in (("A", 1), ("B", 2), ("C", 3))}, days)

    def test_library_strategies_only_use_past_data(self):
        for strategy in (BuyAndHold(), FixedWeights(), TrendFilter(lookback=50), TimeSeriesMomentum(),
                         CrossSectionalMomentum(lookback=120, skip=10, top=2), InverseVolatility(),
                         VolatilityTarget(FixedWeights(every="week")), TD9()):
            with self.subTest(strategy=type(strategy).__name__):
                self.assertTrue(lookahead(strategy, self.panel, cutoffs=6).empty)

    def test_flags_strategies_that_peek(self):
        for strategy in (Peeks(), CenteredTrend()):
            with self.subTest(strategy=type(strategy).__name__):
                self.assertFalse(lookahead(strategy, self.panel, cutoffs=6).empty)
