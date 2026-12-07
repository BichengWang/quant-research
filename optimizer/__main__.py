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

from . import td9, timed, timed_report, turtle_report
from .pairs import optimize
from .universe import Split


def values(kind):
    def parse(text):
        try:
            return tuple(kind(item) for item in text.split(","))
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"expected comma-separated values, got {text!r}") from exc
    return parse


def percentages(text):
    return tuple(round(v / 100, 10) for v in values(float)(text))


def weights(text):
    try:
        return {name.strip(): float(value) for name, value in (item.split("=") for item in text.split(","))}
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"expected name=weight pairs, got {text!r}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    grid = commands.add_parser("td9", help="search TD setup and buy/sell fractions over a frozen universe")
    grid.add_argument("snapshot", type=Path)
    grid.add_argument("--output-dir", type=Path, required=True)
    space, split = td9.Space(), Split()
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

    strat = commands.add_parser("timed", help="search the parameterized 9-bar TD9 strategy with Optuna")
    strat.add_argument("snapshot", type=Path)
    strat.add_argument("--output-dir", type=Path, required=True)
    defaults = timed.Objective()
    strat.add_argument("--objective", choices=("constrained", "weighted"), default=defaults.kind)
    strat.add_argument("--maximize", choices=("sortino", "sharpe", "alpha", "cagr"), default=defaults.maximize,
                       help="portfolio metric a constrained search maximizes")
    strat.add_argument("--max-drawdown", type=float, default=defaults.max_drawdown)
    strat.add_argument("--max-wiped", type=float, default=defaults.max_wiped,
                       help="largest share of stock accounts allowed to lose all their equity")
    strat.add_argument("--min-beta", type=float, default=defaults.min_beta, help="lowest portfolio beta allowed")
    strat.add_argument("--max-beta", type=float, default=defaults.max_beta, help="highest portfolio beta allowed")
    strat.add_argument("--weights", type=weights, default=defaults.weights,
                       help="weighted objective, e.g. cagr=1,sharpe=1,sortino=1,alpha=1,max_drawdown=2,wiped=1")
    strat.add_argument("--trials", type=int, default=300)
    strat.add_argument("--seed", type=int, default=7)
    strat.add_argument("--max-leverage", type=float, default=timed.Space().size_max)
    strat.add_argument("--max-hold", type=int, default=timed.Space().hold_max)
    strat.add_argument("--train-end", type=iso_date, default=split.train_end)
    strat.add_argument("--holdout-start", type=iso_date, default=split.holdout_start)
    strat.add_argument("--min-sessions", type=int, default=split.min_sessions)
    strat.add_argument("--workers", type=int)
    strat.add_argument("--limit", type=int, help="first N roster names only, for a pilot")
    execution_args(strat, json_output=False)
    strat.set_defaults(borrow_apr=0.05)

    report = commands.add_parser("report", help="render the standard HTML report of a timed or turtle run directory")
    report.add_argument("run", type=Path)
    report.add_argument("--output", type=Path, help="HTML file to write (default: <run>/report.html)")
    report.add_argument("--site-root", help="relative path from the report to the site root, e.g. ../../../")

    turtle = commands.add_parser("turtle", help="search the parameterized Turtle system on 23 ETFs with Optuna")
    turtle.add_argument("--raw", type=Path, default=Path("data/turtle/raw"),
                        help="frozen bars from python -m experiments.turtle.study --fetch")
    turtle.add_argument("--output-dir", type=Path, required=True)
    turtle.add_argument("--maximize", choices=("sharpe", "sortino", "cagr", "calmar"), default="sharpe",
                        help="training metric to maximize; Sharpe and Sortino are over the T-bill")
    turtle.add_argument("--max-drawdown", type=float, default=0.35, help="largest training drawdown allowed")
    turtle.add_argument("--trials", type=int, default=300)
    turtle.add_argument("--seed", type=int, default=7)
    turtle.add_argument("--cost-bp", type=float, default=5.0, help="cost per side, basis points of traded value")
    turtle.add_argument("--train-start", type=iso_date, default=date(2008, 1, 2))
    turtle.add_argument("--train-end", type=iso_date, default=date(2018, 12, 31))
    turtle.add_argument("--holdout-start", type=iso_date, default=date(2019, 1, 2))

    args = parser.parse_args()
    if args.command == "report":
        search = json.loads((args.run / "summary.json").read_text(encoding="utf-8")).get("search")
        builder = turtle_report if search == "turtle" else timed_report
        print(builder.build(args.run, args.output, args.site_root))
        return
    try:
        if args.command == "turtle":
            from . import turtle as turtle_search  # needs pandas; the other commands do not
            result = turtle_search.run(
                args.raw, args.output_dir, turtle_search.Objective(args.maximize, args.max_drawdown),
                split=turtle_search.Split(args.train_start, args.train_end, args.holdout_start),
                cost_bp=args.cost_bp, trials=args.trials, seed=args.seed)
            print_turtle(result)
            return
        execution = Execution(args.capital, args.fee, args.slippage, args.borrow_apr)
        if args.command == "timed":
            result = timed.run(
                args.snapshot, args.output_dir,
                timed.Objective(args.objective, args.maximize, args.max_drawdown, args.max_wiped,
                                args.min_beta, args.max_beta, args.weights),
                space=timed.Space(hold_max=args.max_hold, base_max=min(1.5, args.max_leverage),
                                  size_max=args.max_leverage, sell_min=-args.max_leverage),
                split=Split(args.train_end, args.holdout_start, args.min_sessions),
                execution=execution, trials=args.trials, seed=args.seed, workers=args.workers, limit=args.limit)
            print_timed(result)
            return
        if args.command == "td9":
            result = td9.run(
                args.snapshot, args.output_dir,
                td9.Space(args.periods, args.lags, args.counts, args.buy_pcts, args.sell_pcts),
                Split(args.train_end, args.holdout_start, args.min_sessions),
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


def print_timed(result):
    winner = result["summary"]["winner"]
    print(f"Winner (trial {winner['trial']}): {winner['label']}")
    print(f"Deflated Sharpe probability: {winner['deflated_sharpe']['dsr']}")
    print(f"{'Setting':58} {'CAGR':>7} {'Sharpe':>6} {'Sortino':>7} {'Alpha':>7} {'Beta':>5} {'MaxDD':>6}  (holdout)")
    for row in result["evaluation"]:
        print(f"{row['setting'][:58]:58} {row['holdout_cagr']:7.2%} {row['holdout_sharpe']:6.2f} "
              f"{row['holdout_sortino']:7.2f} {row['holdout_alpha']:+7.2%} {row['holdout_beta']:5.2f} "
              f"{row['holdout_max_drawdown']:6.1%}  {row['role']}")


def print_turtle(result):
    winner = result["summary"]["winner"]
    print(f"Winner (trial {winner['trial']}): {winner['label']}")
    print(f"Deflated Sharpe probability: {winner['deflated_sharpe']['dsr']}")
    print(f"{'Setting':58} {'CAGR':>7} {'Sharpe':>6} {'MaxDD':>6} {'Exposure':>8}  (holdout)")
    for row in result["evaluation"]:
        exposure = row["holdout_gross_exposure"]
        print(f"{row['setting'][:58]:58} {row['holdout_cagr']:7.2%} {row['holdout_sharpe']:6.2f} "
              f"{row['holdout_max_drawdown']:6.1%} {'' if exposure is None else f'{exposure:7.2f}x':>8}  {row['role']}")


if __name__ == "__main__":
    main()
