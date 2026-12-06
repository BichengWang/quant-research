"""Reliability report for the frozen model: before/after calibration, by period.

Calibration was fitted inside each walk-forward fold on training rows only, so the holdout
columns below are a report, never an input to selection.
"""

import argparse
from pathlib import Path

import pandas as pd

from . import features
from .models.calibration import (calibration_stats, horizon_label, reliability,
                                 walk_forward_calibrated)
from .models.spec import CONFIG_PATH, build_factory, load_config, walk_frame

PERIODS = [("pre_holdout", "2005-01-01", "2020-01-01"), ("holdout", "2020-01-01", None)]


def rule_calibration_frame(panel, config):
    """Diagnostic nested calibration of a rule's 0/1 signal (never used by its exposure map).

    Rules output decisions, not probabilities, so the frozen strategy thresholds the raw
    signal.  Calibrating it here only answers how well those decisions match realised
    frequencies; it does not change the frozen allocation.
    """
    return walk_forward_calibrated(
        panel, build_factory(config), features.feature_columns(),
        label_col=config.get("label_col", "label"),
        purge_weeks=int(config.get("purge_weeks", 4)),
        calibration_years=int(config.get("calibration", {}).get("years", 3)),
        method="auto", refit_full=True, start_year=2005, stop_year=None,
        min_coverage_years=0.0)


def _mask(index, start, end):
    keep = index >= pd.Timestamp(start)
    if end is not None:
        keep &= index < pd.Timestamp(end)
    return keep


def report_ticker(ticker, panel, config):
    if config["family"] == "rule":
        frame = rule_calibration_frame(panel, config)
    else:
        frame = walk_frame(panel, config)
    label = horizon_label(panel, config["horizon_weeks"])
    summary, deciles = [], []
    for period, start, end in PERIODS:
        sub = frame[_mask(frame.index, start, end) & frame.p_cal.notna()]
        if sub.empty:
            continue
        y = label.reindex(sub.index)
        for kind, column in (("before", "p_raw"), ("after", "p_cal")):
            stats = calibration_stats(sub[column], y)
            summary.append({"ticker": ticker, "period": period, "kind": kind, **stats})
            if kind == "after" or (sub["calibration"] == "none").all():
                table, _ = reliability(sub[column], y)
                for row in table.itertuples(index=False):
                    deciles.append({"ticker": ticker, "period": period, "kind": kind,
                                    "bucket": int(row.bucket), "n": int(row.n),
                                    "mean_pred": float(row.mean_p),
                                    "mean_realized": float(row.mean_y)})
    preds = frame.reset_index().rename(columns={"index": "date"})
    preds.insert(1, "ticker", ticker)
    preds["label"] = label.to_numpy()
    return summary, deciles, preds


def _md_table(frame):
    lines = ["| Ticker | Period | Stage | N | Brier | LogLoss | AUC | ECE |",
             "|---|---|---|---|---|---|---|---|"]
    for row in frame.itertuples(index=False):
        lines.append(f"| {row.ticker} | {row.period} | {row.kind} | {row.n} "
                     f"| {row.brier:.4f} | {row.log_loss:.4f} | {row.auc:.4f} "
                     f"| {row.ece:.4f} |")
    return "\n".join(lines)


def _md_deciles(frame):
    lines = ["| Ticker | Period | Stage | Decile | N | Mean P | Realized |",
             "|---|---|---|---|---|---|---|"]
    for row in frame.itertuples(index=False):
        lines.append(f"| {row.ticker} | {row.period} | {row.kind} | {row.bucket} "
                     f"| {row.n} | {row.mean_pred:.3f} | {row.mean_realized:.3f} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--tickers", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, default=Path("data/macro-regime/results/frozen"))
    args = parser.parse_args()

    config = load_config(args.config)
    book = features.Book()
    summaries, deciles, preds = [], [], []
    for ticker in args.tickers:
        panel = features.build_features(ticker, book)
        summary, table, pred = report_ticker(ticker, panel, config)
        summaries.extend(summary)
        deciles.extend(table)
        preds.append(pred)

    args.out.mkdir(parents=True, exist_ok=True)
    summary_frame = pd.DataFrame(summaries)
    decile_frame = pd.DataFrame(deciles)
    summary_frame.to_csv(args.out / "calibration.csv", index=False)
    decile_frame.to_csv(args.out / "calibration_deciles.csv", index=False)
    pd.concat(preds).to_csv(args.out / "calibration_predictions.csv", index=False)

    lines = [
        "# Frozen-model calibration", "",
        f"Config: `{args.config}` (family={config['family']}, "
        f"horizon={config['horizon_weeks']}w, calibration={config['calibration']}).", "",
    ]
    if config["family"] == "rule":
        lines += [
            "The frozen predictor is a rule whose output is a decision (0/1), not a "
            "probability; the exposure map thresholds the raw signal. The before/after "
            "calibration below is a diagnostic fitted with the same nested fold scheme, "
            "it does not alter the frozen allocation.", "",
        ]
    lines += [
        "Calibrators are fitted per fold on the last 3 training years with the base model "
        "trained without those years; the base model is then refit on the full training "
        "window. Holdout columns are reported only.", "",
        _md_table(summary_frame), "", "## Reliability deciles (after)", "",
        _md_deciles(decile_frame), "",
    ]
    (args.out / "calibration.md").write_text("\n".join(lines) + "\n")
    print(summary_frame.to_string(index=False))
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
