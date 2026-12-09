import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import pandas as pd

from backtest.experiment import build, expand, run_experiment
from backtest.strategies import TD9, CrossSectionalMomentum, FixedWeights, Optimized, VolatilityTarget
from quant_research.market import save_csv
from tests.backtest.synthetic import walks
from tests.optimizer.synthetic import sessions

CONFIG = """
name = "Synthetic"
[data]
symbols = ["AAA", "BBB", "CCC"]
data_dir = "{data}"
[backtest]
start = "{start}"
holdout = "{holdout}"
benchmark = "AAA"
[execution]
fee = 1.0
fee_bps = 2.0
[validation]
pbo_splits = 6
cpcv = {{ folds = 5, test_folds = 2, purge = 5 }}
walk_forward = {{ train = 200, test = 100 }}
spa_reps = 200
bootstrap_reps = 200
lookahead_cutoffs = 3
[[strategy]]
kind = "CrossSectionalMomentum"
name = "Momentum"
params = {{ lookback = [40, 80], top = [1, 2], skip = 0 }}
[[strategy]]
kind = "FixedWeights"
"""


class ConfigTests(TestCase):
    def test_expands_grids_and_builds_nested_strategies(self):
        settings = expand({"kind": "CrossSectionalMomentum", "name": "M", "params": {"lookback": [60, 120], "top": 2}})
        self.assertEqual(list(settings), ["M (lookback=60)", "M (lookback=120)"])
        self.assertEqual(settings["M (lookback=120)"], CrossSectionalMomentum(lookback=120, top=2))
        target = build({"kind": "VolatilityTarget", "inner": {"kind": "FixedWeights"}, "params": {"target": 0.2}})
        self.assertEqual(target, VolatilityTarget(FixedWeights(), target=0.2))
        self.assertEqual(build({"kind": "TD9", "timed": {"hold": 5, "on_sell": -1.0}}).timed.hold, 5)
        self.assertIsInstance(build({"kind": "Optimized", "estimator": "HierarchicalRiskParity"}), Optimized)
        self.assertIsInstance(build({"kind": "TD9"}), TD9)
        with self.assertRaisesRegex(ValueError, "unknown strategy kind"):
            build({"kind": "Nope"})


class ExperimentTests(TestCase):
    def test_writes_report_results_and_manifest(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            days = sessions(800)
            for symbol, bars in walks(days, ["AAA", "BBB", "CCC"], 9, dividends=True).items():
                save_csv(root / "data" / f"{symbol}.csv", bars)
            config = root / "experiment.toml"
            config.write_text(CONFIG.format(data=root / "data", start=days[100], holdout=days[500]))
            out = run_experiment(config, root / "out", workers=1)
            files = {p.name for p in (root / "out").iterdir()}
            manifest = json.loads((root / "out" / "manifest.json").read_text())
            returns = pd.read_csv(root / "out" / "returns.csv", index_col="day", parse_dates=True)
            html = (root / "out" / "report.html").read_text()

        self.assertTrue({"report.html", "summary.csv", "returns.csv", "equity.csv", "trades.csv", "validation.json",
                         "equity.png", "manifest.json"} <= files)
        self.assertEqual(returns.shape, (700, 5))
        train = returns.loc[:pd.Timestamp(days[499])]
        self.assertEqual(out["pick"], (train.mean() / train.std()).idxmax())
        self.assertEqual(manifest["settings"], 5)
        self.assertEqual(len(manifest["inputs"]), 3)
        self.assertEqual(manifest["holdout"], str(days[500]))
        for key in ("pbo", "cpcv", "spa", "walk_forward", "holdout"):
            self.assertIn(key, out["validation"])
        self.assertIn("Probability of backtest overfitting", html)
        self.assertIn("AAA buy-and-hold", html)
