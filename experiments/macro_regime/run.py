"""CLI: build weekly features, walk forward, backtest and write the macro-regime results."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import features
from .backtest import PERIODS, metrics, simulate, walk_forward
from .models.baselines import BASELINES
from .models.learned import LgbmModel, LogitModel
from .models.spec import exposure_kwargs, frozen_predictions, load_config

LEARNED = {"logit": LogitModel, "lightgbm": LgbmModel}
OOS_START = pd.Timestamp("2005-01-01")


def predictions(panel, config=None):
    columns = features.feature_columns()
    out = {}
    for name, factory in BASELINES.items():
        model = factory().fit(panel[columns], panel["label"])
        out[name] = pd.Series(model.predict_proba(panel[columns]),
                              index=panel.index, name=name)
    for name, factory in LEARNED.items():
        out[name] = walk_forward(panel, factory)
    if config is not None:
        out["frozen"] = frozen_predictions(panel, config)
    return {name: p[p.index >= OOS_START] for name, p in out.items()}


def evaluate(ticker, panel, book, config=None):
    prices = book.price(ticker)
    dff = book.series("DFF")
    rows, pred_rows, equity_rows = [], [], []
    for name, p in predictions(panel, config).items():
        if name == "frozen":
            variants = ("config",)
        else:
            variants = ("binary", "prop") if name in LEARNED else ("binary",)
        for stamp in p.dropna().index:
            pred_rows.append({"date": stamp, "ticker": ticker, "model": name,
                              "p": float(p.loc[stamp]),
                              "label": panel.at[stamp, "label"],
                              "fwd_4w_excess": panel.at[stamp, "fwd_4w_excess"]})
        for variant in variants:
            if variant == "config":
                sim = simulate(prices, p, dff, **exposure_kwargs(config))
            else:
                sim = simulate(prices, p, dff, variant=variant)
            label = panel["label"]
            for period, start, end in PERIODS:
                rows.append({"ticker": ticker, "model": name, "variant": variant,
                             "period": period, **metrics(sim, p, label, start, end)})
            if not sim.empty:
                frame = sim.reset_index().rename(columns={"index": "date"})
                frame.insert(1, "ticker", ticker)
                frame.insert(2, "model", name)
                frame.insert(3, "variant", variant)
                equity_rows.append(frame[["date", "ticker", "model", "variant", "equity", "position"]])
    return rows, pred_rows, equity_rows


def _md_table(rows, ticker, period):
    subset = [r for r in rows if r["ticker"] == ticker and r["period"] == period]
    if not subset:
        return ""
    cols = [("model", "Model"), ("cagr", "CAGR"), ("vol", "Vol"), ("sharpe", "Sharpe"),
            ("sortino", "Sortino"), ("max_dd", "MaxDD"), ("calmar", "Calmar"),
            ("avg_exposure", "AvgExp"), ("turnover", "Turnover"), ("switches", "Switches"),
            ("auc", "AUC"), ("brier", "Brier"), ("log_loss", "LogLoss"), ("hit_rate", "HitRate")]
    head = "| " + " | ".join(label for _, label in cols) + " |"
    rule = "|" + "|".join("---" for _ in cols) + "|"
    lines = [head, rule]
    for row in subset:
        name = row["model"] + ("_prop" if row["variant"] == "prop" else "")
        cells = [name]
        for key, _ in cols[1:]:
            value = row.get(key, np.nan)
            if isinstance(value, (int, np.integer)):
                cells.append(str(value))
            elif key in ("switches",):
                cells.append("" if value != value else str(int(value)))
            else:
                cells.append("" if value != value else f"{value:.4f}")
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _clean(value):
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def write_outputs(out, rows, pred_rows, equity_rows, coverage):
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(pred_rows).to_csv(out / "oos_predictions.csv", index=False)
    if equity_rows:
        pd.concat(equity_rows).to_csv(out / "equity.csv", index=False)
    (out / "metrics.json").write_text(json.dumps(_clean(rows), indent=2) + "\n")
    tickers = sorted({r["ticker"] for r in rows})
    blocks = []
    for ticker in tickers:
        blocks.append(f"## {ticker}\n")
        for period, _, _ in PERIODS:
            table = _md_table(rows, ticker, period)
            if table:
                blocks.append(f"### {period}\n\n{table}\n")
    blocks.append("## Feature coverage (first non-NaN week)\n")
    cover = pd.DataFrame(coverage).reset_index().rename(columns={"index": "feature"})
    head = "| Feature | " + " | ".join(cover.columns[1:]) + " |"
    lines = [head, "|" + "|".join("---" for _ in cover.columns) + "|"]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in cover.itertuples(index=False)]
    blocks.append("\n".join(lines) + "\n")
    (out / "metrics.md").write_text("\n".join(blocks))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, default=Path("data/macro-regime/results"))
    parser.add_argument("--config", type=Path, default=None,
                        help="frozen.json config; adds the calibrated frozen model")
    args = parser.parse_args()
    config = load_config(args.config) if args.config else None

    book = features.Book()
    rows, pred_rows, equity_rows, coverage = [], [], [], {}
    for ticker in args.tickers:
        panel = features.build_features(ticker, book)
        coverage[ticker] = features.coverage(panel)
        ticker_rows, ticker_preds, ticker_equity = evaluate(ticker, panel, book, config)
        rows.extend(ticker_rows)
        pred_rows.extend(ticker_preds)
        equity_rows.extend(ticker_equity)
        print(f"{ticker}: {len(panel)} weeks, "
              f"{panel.first_valid_index().date()} to {panel.index[-1].date()}")
        for period, _, _ in PERIODS:
            table = _md_table(ticker_rows, ticker, period)
            if table:
                print(f"\n{ticker} {period}\n{table}")

    write_outputs(args.out, rows, pred_rows, equity_rows, coverage)
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
