"""Replay the selected hourly or daily model on QQQ with training restricted to the original assets."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .evaluate import CLASSES, forecast_year, metrics, paired_differences, read_panel


def transfer(source, target, horizon, first_year, last_year):
    selected = "boost_move" if horizon == "hourly" else "logistic_move"
    if set(target.symbol.unique()) != {"QQQ"} or "QQQ" in source.symbol.unique():
        raise ValueError("QQQ must appear only in the test panel")
    features = lambda panel: {col for col in panel if col.startswith(("own_", "ctx_"))}
    if features(source) != features(target):
        raise ValueError("source and target predictor schemas differ")
    years = target.session.dt.year
    reports = []
    references = ["prior", "history", "boost_context"]
    if horizon == "hourly":
        references.append("clock_prior")
    # The original hourly training source ends in Q1 2021. Later QQQ targets, if
    # available, must use the 2021 vintage with its full 2020 calibration year.
    latest_vintage = source.session.dt.year.max()
    for year in range(first_year, last_year + 1):
        sample = target[years == year]
        if sample.empty:
            raise ValueError(f"no QQQ targets in {year}")
        vintage = min(year, latest_vintage)
        forecasts = forecast_year(source, vintage, targets=sample)
        forecasts = forecasts[forecasts.model.isin([selected, *references])].copy()
        forecasts["vintage"] = vintage
        reports.append(forecasts)
    rows = pd.concat(reports, ignore_index=True)
    return rows, selected, references


def execution_panel(chosen, target, daily_path, hourly_path, start, end):
    daily = pd.read_csv(daily_path, parse_dates=["day"]).rename(columns={"day": "session"})
    if hourly_path:
        bars = pd.read_parquet(hourly_path)
        bars["session"] = pd.to_datetime(bars["session"]).dt.normalize()
        bars = bars.merge(daily[["session", "dividend"]], on="session", how="left", validate="many_to_one")
        key = "target_open_time"
    else:
        bars = daily
        key = "session"
    bars = bars[bars.session.between(start, end)].copy()
    expected_days = daily.loc[daily.session.between(start, end), "session"]
    if set(expected_days) != set(bars.session):
        raise ValueError("execution window is missing an entire QQQ session")
    if bars.dividend.isna().any() or not np.isfinite(bars[["open", "high", "low", "close", "volume"]]).all().all():
        raise ValueError("missing prices, volume or dividend coverage in the execution window")
    meta = target.set_index("bar_time").loc[chosen.bar_time]
    signals = pd.DataFrame({key: chosen.bar_time.to_numpy(), "asof": meta["asof"].to_numpy(),
                            "expected_return": chosen.expected_return.to_numpy(),
                            "forecast_candle": chosen.bar_return.to_numpy()})
    events = bars.merge(signals, on=key, how="left", validate="one_to_one").sort_values(key)
    eligible = events.expected_return.notna()
    if eligible.sum() != len(chosen):
        raise ValueError("a QQQ forecast is missing its executable candle")
    np.testing.assert_allclose(np.log(events.loc[eligible, "close"] / events.loc[eligible, "open"]),
                               events.loc[eligible, "forecast_candle"], rtol=1e-7, atol=1e-10)
    return events.drop(columns="forecast_candle").assign(eligible=eligible)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="original labeled training panel")
    parser.add_argument("--target", required=True, type=Path, help="QQQ feature panel")
    parser.add_argument("--daily-bars", required=True, type=Path, help="full QQQ daily OHLCV and dividends")
    parser.add_argument("--hourly-bars", type=Path, help="full regular-session OHLCV for hourly replay")
    parser.add_argument("--first-year", type=int, required=True)
    parser.add_argument("--end", type=pd.Timestamp, required=True, help="last session, inclusive")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source, target = read_panel(args.source), read_panel(args.target)
    horizon = "hourly" if "target_open_time" in target else "daily"
    if (horizon == "hourly") != bool(args.hourly_bars):
        parser.error("supply --hourly-bars for an hourly feature panel")
    start = pd.Timestamp(args.first_year, 1, 1)
    target = target[target.session.between(start, args.end)]
    rows, selected, refs = transfer(source, target, horizon, args.first_year, args.end.year)
    args.output.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(args.output / "forecasts.parquet", index=False)
    for model, filename in ((selected, "events.parquet"), ("boost_context", "events-direct.parquet")):
        events = execution_panel(rows[rows.model == model], target, args.daily_bars, args.hourly_bars,
                                 start, args.end)
        events.to_parquet(args.output / filename, index=False)

    results, intervals = [], []
    groups = [("all", rows), *rows.groupby("test_year")]
    for period, group in groups:
        for name, part in group.groupby("model"):
            prediction = part[CLASSES].to_numpy().argmax(axis=1)
            results.append(dict(period=period, model=name, accuracy=np.mean(prediction == part.y),
                                move_accuracy=((1 - part.keep > 0.5) == (part.y != 1)).mean(),
                                **metrics(part)))
        diffs = paired_differences(group, [(selected, ref) for ref in refs])
        intervals.append(diffs.assign(period=period))
    pd.DataFrame(results).to_csv(args.output / "scores.csv", index=False, float_format="%.8f")
    pd.concat(intervals).to_csv(args.output / "paired.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
