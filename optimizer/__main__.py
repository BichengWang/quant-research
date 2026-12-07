"""Tune strategy hyperparameters on training data and score the choice on a later holdout."""

import argparse
import csv
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from quant_research.__main__ import (
    execution_args,
    inputs,
    iso_date,
    print_header,
    print_summary,
)
from quant_research.engine import Execution
from quant_research.market import load_csv

from . import td9
from .pairs import optimize


def values(kind):
    def parse(text):
        try:
            return tuple(kind(item) for item in text.split(","))
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"expected comma-separated values, got {text!r}") from exc
    return parse


def percentages(text):
    return tuple(round(v / 100, 10) for v in values(float)(text))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    grid = commands.add_parser("td9", help="search TD setup and buy/sell fractions over a frozen universe")
    grid.add_argument("snapshot", type=Path)
    grid.add_argument("--output-dir", type=Path, required=True)
    space, split = td9.Space(), td9.Split()
    grid.add_argument("--periods", type=values(str), default=space.periods, help="daily,weekly")
    grid.add_argument("--lags", type=values(int), default=space.lags, help="setup comparison lag (TD9: 4)")
    grid.add_argument("--counts", type=values(int), default=space.counts, help="setup length (TD9: 9)")
    grid.add_argument("--buy-pcts", type=percentages, default=space.buys,
                      help="percent of affordable shares bought per buy setup")
    grid.add_argument("--sell-pcts", type=percentages, default=space.sells,
                      help="percent of held shares sold per sell setup")
    grid.add_argument("--train-end", type=iso_date, default=split.train_end)
    grid.add_argument("--holdout-start", type=iso_date, default=split.holdout_start)
    grid.add_argument("--min-sessions", type=int, default=split.min_sessions)
    grid.add_argument("--workers", type=int)
    grid.add_argument("--limit", type=int, help="first N roster names only, for a pilot")
    execution_args(grid, json_output=False)

    pairs = commands.add_parser("pairs", help="rank 25 weekly sizing pairs on QQQ/SPY training data")
    inputs(pairs)
    execution_args(pairs)
    for flag, fallback in (
        ("train-start", "2015-04-16"), ("train-end", "2022-12-30"),
        ("holdout-start", "2023-01-03"), ("holdout-end", "2026-12-03"),
    ):
        pairs.add_argument(f"--{flag}", type=iso_date, default=date.fromisoformat(fallback))

    args = parser.parse_args()
    try:
        execution = Execution(args.capital, args.fee, args.slippage, args.borrow_apr)
        if args.command == "td9":
            result = td9.run(
                args.snapshot, args.output_dir,
                td9.Space(args.periods, args.lags, args.counts, args.buy_pcts, args.sell_pcts),
                td9.Split(args.train_end, args.holdout_start, args.min_sessions),
                execution, args.workers, args.limit)
            print_holdout(result["summary"])
            return
        markets = {symbol: load_csv(args.data_dir / f"{symbol}.csv") for symbol in args.tickers}
        chosen, ranks, holdout = optimize(markets, args.train_start, args.train_end,
                                         args.holdout_start, args.holdout_end, execution)
        if args.json:
            print(json.dumps({
                "selected": asdict(chosen),
                "training": [{"sizing": asdict(s), "worst_calmar": score,
                              "metrics": {t: asdict(m) for t, m in results.items()}}
                             for score, _, _, s, results in ranks],
                "holdout": [{"sizing": asdict(s), "metrics": {t: asdict(m) for t, m in results.items()}}
                            for s, results in holdout],
            }, default=str, indent=2))
            return
        print(f"Training {args.train_start} to {args.train_end}: "
              f"{chosen.buy:.0%} buy / {chosen.sell:.0%} sell; worst Calmar {ranks[0][0]:.3f}")
        for sizing, results in holdout:
            print(f"\nHoldout — {sizing.buy:.0%} buy / {sizing.sell:.0%} sell")
            print_header()
            for symbol, summary in results.items():
                print_summary(symbol, summary)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


def print_holdout(summary):
    print(f"{'Holdout medians':52} {'CAGR':>7} {'Sharpe':>6} {'Sortino':>7} {'Alpha':>7} {'Beta':>5} {'MaxDD':>6} {'Beat':>5}")
    for row in summary:
        print(f"{row['setting']:52} {row['holdout_cagr']:7.2%} {row['holdout_sharpe']:6.2f} {row['holdout_sortino']:7.2f} "
              f"{row['holdout_alpha']:+7.2%} {row['holdout_beta']:5.2f} {row['holdout_max_drawdown']:6.1%} "
              f"{row['holdout_beat']:5.0%}  {row['role']}")


if __name__ == "__main__":
    main()
