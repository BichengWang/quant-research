"""Summarize the two funded QQQ replays and plot their session-close equity."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import StrMethodFormatter


def report(root, output):
    output.mkdir(parents=True, exist_ok=True)
    records = []
    scores = []
    figure, axes = plt.subplots(1, 2, figsize=(9.4, 4.0), layout="constrained")
    for axis, horizon in zip(axes, ["hourly", "daily"]):
        fit = root / f"qqq-{horizon}-fit"
        scores.append(pd.read_csv(fit / "scores.csv").assign(horizon=horizon))
        for sample, suffix in [("all", ""), ("final", "-final")]:
            for model in ("selected", "direct"):
                replay = fit / (model + suffix)
                stats = pd.read_csv(replay / "summary.csv")
                if model == "direct":
                    stats = stats[stats.policy == "forecast"]
                stats = stats.copy()
                stats["policy"] = stats.policy.replace({"forecast": model})
                records.append(stats.assign(horizon=horizon, sample=sample))
                if sample == "all":
                    equity = pd.read_csv(replay / "daily_equity.csv", parse_dates=["session"])
                    equity = equity[equity.cost_bps == 5]
                    axis.plot(equity.loc[equity.policy == "forecast", "session"],
                              equity.loc[equity.policy == "forecast", "equity"],
                              label="Move model" if model == "selected" else "Three-class LightGBM",
                              color="#0a6860" if model == "selected" else "#a44b19", linewidth=1.8)
                    if model == "selected":
                        passive = equity[equity.policy == "buy_hold"]
                        axis.plot(passive.session, passive.equity, label="Buy and hold",
                                  color="#516077", linewidth=1.4)
        axis.set_title(f"{horizon.capitalize()} QQQ")
        axis.set_ylabel("Account value")
        axis.yaxis.set_major_formatter(StrMethodFormatter("${x:,.0f}"))
        axis.grid(axis="y", alpha=0.2)
        axis.spines[["right", "top"]].set_visible(False)
        axis.tick_params(axis="x", labelrotation=30)
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, ncol=3, loc="outside lower center", frameon=False)
    figure.suptitle("QQQ equity at session close · 5 bp round-trip cost")
    figure.savefig(output / "qqq-equity.png", dpi=170)
    plt.close(figure)
    result = pd.concat(records, ignore_index=True)
    cols = ["horizon", "sample", *[c for c in result if c not in ("horizon", "sample")]]
    result[cols].to_csv(output / "qqq-performance.csv", index=False, float_format="%.10f")
    pd.concat(scores, ignore_index=True).to_csv(output / "qqq-forecast-scores.csv", index=False,
                                               float_format="%.8f")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("data/market-state"))
    parser.add_argument("--output", type=Path, default=Path("pages/research/qqq-backtest"))
    args = parser.parse_args()
    report(args.runs, args.output)
