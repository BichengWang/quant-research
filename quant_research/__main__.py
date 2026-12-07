"""Download daily bars, run TD9, or replay a frozen universe. Tuning lives in `python3 -m optimizer`."""

import argparse
import csv
import json
from dataclasses import asdict
from datetime import date
from math import isfinite
from pathlib import Path

from .batch import replay
from .engine import Execution, Summary, simulate, strategy_orders
from .market import fetch_yahoo, load_csv, save_csv, ticker
from .snapshot import freeze
from .td9 import Sizing, Timed, signals_at_open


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
    parser.add_argument("--borrow-apr", type=float, default=defaults.borrow_apr,
                        help="annual rate on borrowed cash, e.g. 0.05 (used only above 100%% exposure)")
    if json_output:
        parser.add_argument("--json", action="store_true", help="emit JSON instead of a summary table")


def exposure(value):
    rate = float(value)
    if not isfinite(rate):
        raise argparse.ArgumentTypeError("exposure must be a finite percentage")
    return rate / 100


def sizing_args(parser):
    parser.add_argument("--period", choices=("daily", "weekly"), default="weekly")
    parser.add_argument("--buy-pct", type=percentage, default=Sizing().buy)
    parser.add_argument("--sell-pct", type=percentage, default=Sizing().sell)
    parser.add_argument("--fixed-shares", type=int, help="enter only when flat; exit the whole position")
    timed = parser.add_argument_group("timed rule (replaces the ratio sizing when --hold is set)")
    timed.add_argument("--hold", type=int, help="bars to hold each setup's exposure before reverting")
    timed.add_argument("--hold-sell", type=int, help="bars to hold after a sell setup (default: --hold)")
    timed.add_argument("--rebalance-weeks", type=int,
                       help="also re-size the position to its exposure every this many weeks")
    timed.add_argument("--base-pct", type=exposure, default=0.0, help="exposure between setups (default 0)")
    timed.add_argument("--on-buy-pct", type=exposure, help="exposure after a buy setup; 100 long, -100 short")
    timed.add_argument("--on-sell-pct", type=exposure, help="exposure after a sell setup")


def strategy(args) -> Sizing | Timed:
    if args.hold is None:
        return Sizing(args.buy_pct, args.sell_pct, args.fixed_shares)
    return Timed(args.hold, args.base_pct, args.on_buy_pct, args.on_sell_pct, args.hold_sell, args.rebalance_weeks)


def print_summary(symbol: str, result: Summary):
    def number(value, spec):
        return format(value, spec) if value is not None else "n/a"

    print(f"{symbol:6} {result.first_day} to {result.last_day}  "
          f"{result.total_return:+8.2%}  {result.max_drawdown:7.2%}  "
          f"{number(result.sharpe, '6.2f'):>6}  {number(result.sortino, '7.2f'):>7}  {number(result.alpha, '+7.2%'):>8}  "
          f"{number(result.beta, '6.2f'):>6}  {result.orders:5d}")


def print_header():
    print("Ticker Actual dates                 Return   Max DD  Sharpe  Sortino     Alpha    Beta  Fills")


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

    args = parser.parse_args()
    try:
        if args.command == "snapshot":
            print(freeze(roster=args.roster, as_of=args.as_of, universe_source=args.universe_source,
                         price_source=args.price_source, data_dir=args.data_dir, calendar_path=args.calendar,
                         snapshot_dir=args.snapshot_dir, end=args.end))
            return
        if args.command == "batch":
            manifest = replay(args.snapshot, args.output_dir, args.period, strategy(args),
                              Execution(args.capital, args.fee, args.slippage, args.borrow_apr), args.allow_gaps)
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
        execution = Execution(args.capital, args.fee, args.slippage, args.borrow_apr)
        if args.command == "run":
            rules = strategy(args)
            result = {}
            if not args.json:
                print_header()
            for symbol, bars in markets.items():
                fills = [] if args.json else None
                orders = strategy_orders(rules, bars, signals_at_open(bars, args.period), args.period, execution)
                summary = simulate(bars, orders, args.start, args.end, execution, fills=fills)
                if args.json:
                    result[symbol] = {"summary": asdict(summary), "fills": [asdict(f) for f in fills]}
                else:
                    print_summary(symbol, summary)
            if args.json:
                print(json.dumps(result, default=str, indent=2))
    except (ValueError, OSError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
