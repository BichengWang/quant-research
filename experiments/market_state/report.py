"""Collect the four walk-forward runs and draw the final-period reliability plots."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=Path("data/market-state"))
    parser.add_argument("--output", type=Path, default=Path("pages/research/market-state"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    tables = []
    fig, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(8.2, 4.4), layout="constrained")
    for ax, horizon, title, model in zip(
        axes, ("hourly", "daily"), ("Hourly SPY", "Daily equities"), ("boost_move", "logistic_move"),
    ):
        for stage, suffix in [("development", "-fit"), ("final", "-final-fit")]:
            folder = args.runs / f"{horizon}{suffix}"
            scores = pd.read_csv(folder / "scores.csv")
            tables.append(scores.assign(horizon=horizon, sample=stage))
        final = scores[(scores.model == model) & (scores.period == "all")].iloc[0]
        cal = pd.read_csv(folder / "calibration.csv")
        bins = cal[(cal.model == model) & (cal.label == "keep") & (cal["count"] >= 20)]
        ax.plot([0, 1], [0, 1], "--", color="#92999e", linewidth=1)
        ax.scatter(bins.forecast, bins.observed, s=34, color="#076754", zorder=3)
        for row in bins.itertuples():
            ax.annotate(f"{row.count:,}", (row.forecast, row.observed), xytext=(5, 4),
                        textcoords="offset points", fontsize=8)
        ax.set_title(f"{title}  ·  {final.sessions:,} sessions", fontsize=12)
        ax.set(xlim=(0.10, 0.83), ylim=(0.10, 0.86), xlabel="Forecast probability")
        ax.set_aspect("equal", adjustable="box")
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(alpha=0.16)
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Observed frequency")
    fig.suptitle("How often did a predicted quiet bar stay inside the band?", fontsize=14)
    fig.supxlabel("Labels count forecasts in each 10-point probability bin. Bins with fewer than 20 are omitted.",
                  fontsize=9)
    fig.savefig(args.output / "market-state-calibration.png", dpi=170)
    plt.close(fig)
    result = pd.concat(tables, ignore_index=True)
    cols = ["horizon", "sample", *[col for col in result if col not in ("horizon", "sample")]]
    result[cols].to_csv(args.output / "market-state-scores.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
