"""Run the evaluation: forecast -> trade -> evaluate -> report.

    uv run --no-project --python 3.13 --with-requirements experiments/forecast_evaluation/requirements.txt \
        python -m experiments.forecast_evaluation.pipeline --output report.json --steps steps/

`--steps` also saves what each step hands to the next one.
"""

import argparse
import csv
import json
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import pandas as pd

from experiments.forecast_evaluation.evaluation import (
    COSTS,
    Replay,
    Settled,
    replay,
    settle,
)
from experiments.forecast_evaluation.forecasts import INDEX, Tradable, clean, read
from experiments.forecast_evaluation.prices import (
    FUNDS,
    WARMUP,
    Market,
    last_session_day,
    load,
)
from experiments.forecast_evaluation.report import build
from experiments.forecast_evaluation.strategy import ForecastStrategy


@dataclass(frozen=True)
class Run:
    market: Market
    forecasts: list[Tradable]  # step 1
    weights: pd.DataFrame  # step 2
    replay: Replay | None  # step 3: the account
    settled: list[Settled]  # step 3: ended forecasts
    left_out: dict[str, int]
    models: dict[str, Replay | None]  # the strategy on one model's forecasts
    variants: dict[str, Replay | None]  # the strategy with one rule changed


def evaluate(published, market):
    """Steps 1 to 3 on published forecasts."""
    panel = market.panel
    forecasts = clean(published, market.closes)
    strategy = ForecastStrategy(tuple(forecasts))
    weights = strategy.weights(panel)
    settled, left_out = settle(forecasts, market.closes)
    by_model = {name: tuple(t for t in forecasts if t.forecast.model == name) for name in sorted({t.forecast.model for t in forecasts})}
    return Run(market, forecasts, weights, replay(weights, panel, FUNDS), settled, left_out,
               {name: replay(ForecastStrategy(own).weights(panel), panel, FUNDS) for name, own in by_model.items()},
               {"No costs": replay(weights, panel, costs=replace(COSTS, slippage_bps=0.0, short_fee_apr=0.0)),
                "Double costs": replay(weights, panel, costs=replace(COSTS, slippage_bps=2 * COSTS.slippage_bps, short_fee_apr=2 * COSTS.short_fee_apr)),
                "One session late": replay(weights, panel, late=1),
                "Every position at full size": replay(replace(strategy, sized=False).weights(panel), panel)})


def evaluate_through(end, index=INDEX):
    """The evaluation as of the close of `end`, with the forecasts written by then."""
    published = [f for f in read(index) if f.made <= end.toordinal()]
    if not published:
        raise SystemExit(f"no forecasts by {end}")
    first = date.fromordinal(min(f.day for f in published))
    return evaluate(published, load({f.ticker for f in published}, first - WARMUP, end))


def save_steps(run, folder):
    """What each step hands on, as CSV files."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "1-forecasts.csv", "w", newline="", encoding="utf-8") as file:
        out = csv.writer(file)
        out.writerow(["ticker", "model", "date", "trades_after", "rating", "side", "price", "target", "expected_log_return", "horizon", "problem"])
        for t in run.forecasts:
            f = t.forecast
            out.writerow([f.ticker, f.model, date.fromordinal(f.day), date.fromordinal(t.after), f.rating, t.side, t.price, t.target,
                          t.expected, f.horizon_text, t.problem])
    run.weights.dropna(how="all").to_csv(folder / "2-weights.csv")
    if run.replay:
        pd.DataFrame({"strategy": run.replay.result.returns, **run.replay.funds}).to_csv(folder / "3-returns.csv")
        run.replay.trades.to_csv(folder / "3-trades.csv", index=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--index", default=INDEX, help="URL of the report index")
    parser.add_argument("--end", type=date.fromisoformat, default=last_session_day(), help="last price date, YYYY-MM-DD")
    parser.add_argument("--output", type=Path, required=True, help="the report, as JSON")
    parser.add_argument("--steps", type=Path, help="folder for each step's output, as CSV")
    args = parser.parse_args()
    run = evaluate_through(args.end, args.index)
    report = build(run)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    if args.steps:
        save_steps(run, args.steps)
    account = report["all"]["account"]
    print(f"{report['published']} forecasts, {report['all']['ended']} ended, through {report['through']}")
    for line in account["lines"] if account else ():
        print(f"{line['name']}: {line['total']:+.1%}, volatility {line['volatility']:.1%}, Sharpe {line['sharpe'] or 0:.2f}, drawdown {line['drawdown']:.1%}")


if __name__ == "__main__":
    main()
