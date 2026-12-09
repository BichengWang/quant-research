"""`python -m backtest run EXPERIMENT.toml --output-dir DIR`: replay, check and report a portfolio experiment."""

import argparse
from pathlib import Path

from .experiment import run_experiment


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m backtest", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    experiment = commands.add_parser("run", help="run an experiment described by a TOML file")
    experiment.add_argument("config", type=Path)
    experiment.add_argument("--output-dir", type=Path, required=True)
    experiment.add_argument("--workers", type=int, help="processes for the sweep (default: every core)")
    args = parser.parse_args(argv)
    out = run_experiment(args.config, args.output_dir, workers=args.workers)
    selected = out["validation"]["selected"]
    print(f"Pick: {out['pick']} (of {selected['settings_tried']} settings)")
    if "holdout" in out["validation"]:
        holdout = out["validation"]["holdout"]
        print(f"Holdout Sharpe {holdout['sharpe']:.2f}, benchmark {holdout['benchmark']['sharpe']:.2f}")
    if "pbo" in out["validation"]:
        print(f"PBO {out['validation']['pbo']['pbo']:.2f}, SPA p-value {out['validation']['spa']['consistent']:.3f}, "
              f"deflated Sharpe {selected['deflated_sharpe']['dsr']:.2f}")
    print(f"Report: {args.output_dir / 'report.html'}")


if __name__ == "__main__":
    main()
