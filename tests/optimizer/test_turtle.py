import csv
import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np
import pandas as pd

from experiments.turtle import study
from optimizer import turtle


def freeze_random_bars(raw: Path, days: pd.DatetimeIndex, seed: int = 3) -> None:
    """Random-walk daily bars for every input the Turtle study reads, in its frozen CSV layout."""
    rng = np.random.default_rng(seed)
    raw.mkdir(parents=True)
    for symbol in study.INPUTS:
        close = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.012, len(days))))
        opens = np.r_[100, close[:-1]] * np.exp(rng.normal(0, 0.003, len(days)))
        spread = rng.uniform(0.002, 0.012, len(days))
        frame = pd.DataFrame({'date': days.date, 'open': opens, 'high': np.maximum(opens, close) * (1 + spread),
                              'low': np.minimum(opens, close) * (1 - spread), 'close': close, 'adj_close': close})
        if symbol == '^IRX':
            frame[['open', 'high', 'low', 'close', 'adj_close']] = 2.0
        frame.to_csv(study.raw_path(raw, symbol), index=False)


class Space(TestCase):
    def test_original_systems_are_points_of_the_space(self):
        original = {'System 1 (original, 1% risk)': 'system1', 'System 2 (original, 1% risk)': 'system2'}
        for name, system in original.items():
            self.assertEqual(turtle.BASELINES[name].rules(), study.SYSTEMS[system])

    def test_exit_and_fallback_follow_the_entry_channel(self):
        rules = turtle.Params(entry=40, exit_share=0.3, skip=1, shorts=0).rules()
        self.assertEqual((rules.exit, rules.failsafe, rules.skip_after_winner, rules.shorts), (12, 110, True, False))
        self.assertEqual(turtle.Params(entry=10, exit_share=0.1).exit, 2)

    def test_neighbours_stay_inside_the_space(self):
        space = turtle.Space()
        edge = turtle.Params(entry=space.entry_min, risk=space.risk_max, max_units=space.units_max)
        for move, params in turtle.neighbours(edge, space):
            with self.subTest(move=move):
                self.assertTrue(space.entry_min <= params.entry <= space.entry_max)
                self.assertTrue(space.risk_min <= params.risk <= space.risk_max)
                self.assertTrue(1 <= params.max_units <= space.units_max)


class Search(TestCase):
    def test_search_scores_only_training_years_and_freezes_the_winner_first(self):
        days = pd.bdate_range('2006-01-02', '2010-12-31')
        split = turtle.Split(date(2007, 1, 2), date(2008, 12, 31), date(2009, 1, 2))
        with TemporaryDirectory() as tmp:
            raw, out = Path(tmp) / 'raw', Path(tmp) / 'run'
            freeze_random_bars(raw, days)
            result = turtle.run(raw, out, turtle.Objective('sharpe', 1.0), split=split, trials=6,
                                progress=lambda _: None)
            with (out / 'trials.csv').open() as file:
                trials = list(csv.DictReader(file))
            winner = json.loads((out / 'winner.json').read_text())
            report = (out / 'report.html').read_text()

        self.assertEqual(len(trials), 6)
        self.assertTrue(all(row['last_day'] <= '2008-12-31' for row in trials))
        self.assertTrue(all(row['first_day'] >= '2007-01-02' for row in trials))
        roles = [row['role'] for row in result['evaluation']]
        self.assertEqual(roles[0], 'winner')
        self.assertIn('spy_buy_and_hold', [row['setting'] for row in result['evaluation']])
        self.assertTrue(all(row['holdout_first_day'] >= '2009-01-02' for row in result['evaluation']))
        self.assertEqual(winner['label'], result['evaluation'][0]['setting'])
        self.assertIn(f"trial {winner['trial']}", report)
        self.assertIn('Holdout results', report)
