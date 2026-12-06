"""Publish the macro-regime figures and result tables into pages/research/macro-regime/."""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

CURVES = {"buy_hold": "Buy and hold", "credit_rule": "Credit rule (frozen)",
          "sma10m": "10-month SMA", "logit": "All-feature logistic"}


def equity_figure(equity, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=False)
    for ax, ticker in zip(axes, ("SPY", "QQQ")):
        rows = equity[(equity.ticker == ticker) & (equity.variant == "binary")]
        for model, label in CURVES.items():
            curve = rows[rows.model == model].set_index("date").equity
            ax.plot(curve.index, curve, label=label, lw=1.4 if model == "credit_rule" else 1.0)
        ax.axvline(pd.Timestamp("2020-01-01"), color="grey", ls="--", lw=0.8)
        ax.set_yscale("log")
        ax.set_title(f"{ticker}: growth of $1, 2 bp per side")
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("data/macro-regime/results"))
    parser.add_argument("--out", type=Path, default=Path("pages/research/macro-regime"))
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    frozen = args.results / "frozen"
    equity_figure(pd.read_csv(frozen / "equity.csv", parse_dates=["date"]), args.out / "macro-equity.png")
    metrics = pd.DataFrame(pd.read_json(frozen / "metrics.json"))
    keep = ["ticker", "model", "variant", "period", "cagr", "vol", "sharpe", "sortino", "max_dd",
            "calmar", "avg_exposure", "turnover", "switches", "auc", "brier", "log_loss"]
    metrics[keep].round(4).to_csv(args.out / "macro-performance.csv", index=False)
    factors = args.results / "factors"
    for name in ("group_ic_summary", "feature_ic_summary", "rule_filters", "event_summary",
                 "shap_group", "ablations"):
        pd.read_csv(factors / f"{name}.csv").round(4).to_csv(args.out / f"macro-{name.replace('_', '-')}.csv",
                                                             index=False)
    pd.read_csv(args.results / "tune" / "trials.csv").round(4).to_csv(args.out / "macro-trials.csv", index=False)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
