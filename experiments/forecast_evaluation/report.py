"""Step 4, report: the statistics as one JSON file, which the Evaluation page and the monthly report show."""

import hashlib
import math
import subprocess
from dataclasses import asdict
from datetime import date
from pathlib import Path

import numpy as np

from experiments.forecast_evaluation import metrics

ROOT = Path(__file__).resolve().parents[2]
STRATEGY = "experiments/forecast_evaluation/strategy.py"
REPOSITORY = "https://github.com/BichengWang/quant-research"
SCHEMA = 2  # the Evaluation page refuses a file with another number
NAME = "Forecast strategy"
MIN_BOOK_SESSIONS = 20
RATINGS = ("Buy", "Overweight", "Hold", "Underweight", "Sell")


def strategy_version():
    """The strategy file's SHA-256 hash and a link to that exact file; no link for an edit that is not committed."""
    source = (ROOT / STRATEGY).read_bytes()

    def git(*command):
        return subprocess.run(["git", "-C", str(ROOT), *command], capture_output=True, check=True).stdout

    commit = git("log", "-1", "--format=%H", "--", STRATEGY).decode().strip()
    committed = commit and git("show", f"{commit}:{STRATEGY}") == source
    return {"hash": hashlib.sha256(source).hexdigest(), "commit": commit if committed else None,
            "url": f"{REPOSITORY}/blob/{commit}/{STRATEGY}" if committed else None}


def rounded(value):
    """Plain JSON values with six significant digits, and None for what is not a number."""
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    if isinstance(value, (float, np.floating)):
        return float(f"{value:.6g}") if math.isfinite(value) else None
    return int(value) if isinstance(value, np.integer) else value


def estimated(result):
    return asdict(result) if result else None


def account(replay):
    """The account and the funds from the same first open; None while it is too short to describe."""
    if replay is None or len(replay.result.returns) < MIN_BOOK_SESSIONS:
        return None
    lines = {NAME: replay.result.returns, **replay.funds}
    return {"days": [f"{d:%Y-%m-%d}" for d in (replay.bought, *replay.result.returns.index)],
            "lines": [{"name": name, "growth": [1.0, *np.cumprod(1 + returns.to_numpy())], **metrics.line(returns)}
                      for name, returns in lines.items()],
            "statistics": metrics.account(replay), "trades": metrics.trade_statistics(replay.trades),
            "groups": metrics.group_profit(replay), "months": metrics.by_month(replay)}


def view(replay, settled):
    """Everything reported for a set of forecasts."""
    return {"account": account(replay), "ended": len(settled),
            "forecasts": {name: estimated(result) for name, result in metrics.forecast_statistics(settled).items()},
            "expected": [{**band, "adjusted": estimated(band["adjusted"])} for band in metrics.by_expected(settled)],
            "groups": [{**row, **{k: estimated(row[k]) for k in ("directed_return", "error_reduction")}}
                       for row in metrics.group_forecasts(settled)],
            "sessions": [{"sessions": n, "return": estimated(result)} for n, result in metrics.by_session(settled)],
            "ratings": [{"rating": name, "ended": len(part), "return": estimated(metrics.adjusted_return(part))}
                        for name in RATINGS if (part := [row for row in settled if row.forecast.rating == name])]}


def trades(replay):
    """Every position, latest first."""
    if replay is None:
        return []
    return [{**row, "entry": f"{row['entry']:%Y-%m-%d}", "exit": None if row["open"] else f"{row['exit']:%Y-%m-%d}"}
            for row in replay.trades.sort_values(["entry", "ticker"], ascending=[False, True]).to_dict("records")]


def ended(row):
    f = row.forecast
    return {"ticker": f.ticker, "model": f.model, "url": f.url, "date": date.fromordinal(f.day).isoformat(),
            "end_date": date.fromordinal(row.end_day).isoformat(), "horizon": f.horizon_text, "rating": f.rating,
            "start": row.source.price, "target": row.source.target, "end": row.end,
            "expected": None if row.expected is None else math.expm1(row.expected), "realized": math.expm1(row.realized),
            "adjusted": row.adjusted}


def build(run):
    """The report on a pipeline run."""
    def brief(name, replay):
        book = account(replay)
        statistics = book["statistics"] if book else {}
        return {"name": name, **{k: statistics.get(k) for k in ("sessions", "total", "volatility", "sharpe", "drawdown", "beta", "alpha_t")}}

    problems = {}
    for t in run.forecasts:
        if t.problem:
            problems[t.problem] = problems.get(t.problem, 0) + 1
    profit = run.replay.profit.sum() if run.replay else {}
    return rounded({
        "schema": SCHEMA, "strategy": strategy_version(), "through": f"{run.market.panel.days[-1]:%Y-%m-%d}",
        "published": len(run.forecasts), "problems": problems, "open": run.left_out.get("still open", 0),
        "all": {**view(run.replay, run.settled),
                "models": [{**brief(name, replay), "forecasts": sum(t.forecast.model == name for t in run.forecasts)}
                           for name, replay in run.models.items()],
                "variants": [brief(name, replay) for name, replay in run.variants.items()],
                "tickers": sorted(({"ticker": ticker, "profit": value} for ticker, value in profit.items() if value),
                                  key=lambda row: -row["profit"])},
        "models": {name: view(replay, [row for row in run.settled if row.forecast.model == name])
                   for name, replay in run.models.items()},
        "trades": trades(run.replay), "settled": [ended(row) for row in run.settled]})
