"""Download daily bars, run TD9, or reproduce the weekly sizing study."""

import argparse
import csv
import json
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .batch import replay
from .engine import Execution, Summary, backtest
from .market import fetch_yahoo, load_csv, save_csv, ticker
from .optimize import optimize
from .snapshot import freeze
from .td9 import Sizing, signals_at_open


def iso_date(value):
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {value!r}") from exc


def percentage(value):
    rate = float(value)
    if not 0 <= rate <= 100:
        raise argparse.ArgumentTypeError("percentage must be between 0 and 100")
    return rate / 100


def inputs(parser):
    parser.add_argument("tickers", nargs="+", type=ticker)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))


def range_args(parser):
    parser.add_argument("--start", type=iso_date, required=True)
    parser.add_argument("--end", type=iso_date, required=True)


def execution_args(parser, *, json_output=True):
    defaults = Execution()
    parser.add_argument("--capital", type=float, default=defaults.capital)
    parser.add_argument("--fee", type=float, default=defaults.fee, help="dollars per filled order")
    parser.add_argument("--slippage", type=float, default=defaults.slippage, help="dollars per share")
    if json_output:
        parser.add_argument("--json", action="store_true", help="emit JSON instead of a summary table")


def sizing_args(parser):
    parser.add_argument("--period", choices=("daily", "weekly"), default="weekly")
    parser.add_argument("--buy-pct", type=percentage, default=Sizing().buy)
    parser.add_argument("--sell-pct", type=percentage, default=Sizing().sell)
    parser.add_argument("--fixed-shares", type=int, help="enter only when flat; exit the whole position")


def print_summary(symbol: str, result: Summary):
    def number(value, spec):
        return format(value, spec) if value is not None else "n/a"

    print(f"{symbol:6} {result.first_day} to {result.last_day}  "
          f"{result.total_return:+8.2%}  {result.max_drawdown:7.2%}  "
          f"{number(result.sharpe, '6.2f'):>6}  {number(result.alpha, '+7.2%'):>8}  "
          f"{number(result.beta, '6.2f'):>6}  {result.orders:5d}")


def print_header():
    print("Ticker Actual dates                 Return   Max DD  Sharpe     Alpha    Beta  Fills")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    fetch = commands.add_parser("fetch", help="download Yahoo daily bars into local CSV files")
    inputs(fetch)
    range_args(fetch)
    fetch.add_argument("--overwrite", action="store_true", help="replace existing input CSV files")

    run = commands.add_parser("run", help="run one TD9 strategy independently on each ticker")
    inputs(run)
    range_args(run)
    execution_args(run)
    sizing_args(run)

    snapshot = commands.add_parser("snapshot", help="freeze a dated roster and local daily bars")
    snapshot.add_argument("--roster", type=Path, required=True)
    snapshot.add_argument("--as-of", type=iso_date, required=True, help="constituent roster date")
    snapshot.add_argument("--universe-source", required=True)
    snapshot.add_argument("--price-source", required=True)
    snapshot.add_argument("--calendar", type=Path, required=True, help="market-session CSV with a day column")
    snapshot.add_argument("--data-dir", type=Path, default=Path("data"))
    snapshot.add_argument("--snapshot-dir", type=Path, default=Path("data/snapshots"))
    snapshot.add_argument("--end", type=iso_date, help="inclusive cutoff (defaults to last calendar session)")

    batch = commands.add_parser("batch", help="replay a frozen universe and write per-ticker reports")
    batch.add_argument("snapshot", type=Path)
    batch.add_argument("--output-dir", type=Path, required=True)
    batch.add_argument("--allow-gaps", action="store_true", help="score observed history without bridging gaps in TD9")
    sizing_args(batch)
    execution_args(batch, json_output=False)

    tune = commands.add_parser("optimize", help="rank 25 weekly sizing pairs on training data only")
    inputs(tune)
    execution_args(tune)
    for flag, fallback in (
        ("train-start", "2015-04-16"), ("train-end", "2022-12-30"),
        ("holdout-start", "2023-01-03"), ("holdout-end", "2026-12-03"),
    ):
        tune.add_argument(f"--{flag}", type=iso_date, default=date.fromisoformat(fallback))

    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            print(freeze(roster=args.roster, as_of=args.as_of, universe_source=args.universe_source,
                         price_source=args.price_source, data_dir=args.data_dir, calendar_path=args.calendar,
                         snapshot_dir=args.snapshot_dir, end=args.end))
            return
        if args.command == "batch":
            manifest = replay(args.snapshot, args.output_dir, args.period,
                              Sizing(args.buy_pct, args.sell_pct, args.fixed_shares),
                              Execution(args.capital, args.fee, args.slippage), args.allow_gaps)
            print(json.dumps(manifest["counts"], sort_keys=True))
            return
        paths = {symbol: args.data_dir / f"{symbol}.csv" for symbol in args.tickers}
        if args.command == "fetch":
            for symbol, path in paths.items():
                if path.exists() and not args.overwrite:
                    raise ValueError(f"{path} already exists; use --overwrite to refresh it")
                bars = fetch_yahoo(symbol, args.start, args.end)
                save_csv(path, bars)
                print(f"{symbol}: {len(bars)} sessions, {bars[0].day} to {bars[-1].day} → {path}")
            return

        markets = {symbol: load_csv(path) for symbol, path in paths.items()}
        execution = Execution(args.capital, args.fee, args.slippage)
        if args.command == "run":
            sizing = Sizing(args.buy_pct, args.sell_pct, args.fixed_shares)
            result = {}
            if not args.json:
                print_header()
            for symbol, bars in markets.items():
                fills = [] if args.json else None
                summary = backtest(bars, signals_at_open(bars, args.period), args.start,
                                   args.end, sizing, execution, fills=fills)
                if args.json:
                    result[symbol] = {"summary": asdict(summary), "fills": [asdict(f) for f in fills]}
                else:
                    print_summary(symbol, summary)
            if args.json:
                print(json.dumps(result, default=str, indent=2))
            return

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
        else:
            print(f"Training {args.train_start} to {args.train_end}: "
                  f"{chosen.buy:.0%} buy / {chosen.sell:.0%} sell; worst Calmar {ranks[0][0]:.3f}")
            for sizing, results in holdout:
                print(f"\nHoldout — {sizing.buy:.0%} buy / {sizing.sell:.0%} sell")
                print_header()
                for symbol, summary in results.items():
                    print_summary(symbol, summary)
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
