"""TD9 with a timed exit: act on a setup, hold for a fixed number of bars, then revert.

Three experiments split by signal direction, plus one long-only reading of the sell rule and
buy-and-hold through the same engine:

    long          buy setup  -> long for `hold` bars, then flat
    short         sell setup -> short for `hold` bars, then buy back (flat)
    long-short    both legs on one account
    step-aside    hold the stock; sell setup -> sell, buy back after `hold` bars
    buy-and-hold  hold the stock from the first open

Each mode replays every security of a frozen snapshot from cash with the engine's batch
replay (next-open fills, $1 fee, $0.01 slippage, gap-aware counts). The summary adds
pooled event returns: the open-to-open return over `hold` bars after each setup, against
the same security's average return over every `hold`-bar window.

    python3 -m experiments.td9_timed.study <snapshot> --output data/reports/td9-timed
"""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
from itertools import groupby, product
from pathlib import Path
from statistics import fmean, median

from quant_research.batch import replay, setup_signals
from quant_research.engine import Execution
from quant_research.market import load_csv
from quant_research.snapshot import Calendar, checked_bytes
from quant_research.td9 import Timed, period_key

PERIODS = ("daily", "weekly")
MODES = {  # base exposure, exposure after a buy setup, exposure after a sell setup
    "long": (0.0, 1.0, None),
    "short": (0.0, None, -1.0),
    "long-short": (0.0, 1.0, -1.0),
    "step-aside": (1.0, None, 0.0),
    "buy-and-hold": (1.0, None, None),
}
METRICS = ("cagr", "sharpe", "alpha", "beta", "max_drawdown")


def run_mode(job, snapshot: Path, output: Path, hold: int, execution: Execution):
    period, mode = job
    base, on_buy, on_sell = MODES[mode]
    folder = output / f"{period}-{mode}"
    replay(snapshot, folder, period, Timed(hold, base, on_buy, on_sell), execution, allow_gaps=True)
    with (folder / "metrics.csv").open(newline="", encoding="utf-8") as file:
        return job, list(csv.DictReader(file))


def summarize(rows: list[dict]) -> dict:
    """Cross-sectional medians. An account a short wiped out counts as a -100% CAGR and a 100%
    drawdown; Sharpe, alpha and beta use the accounts that survived."""
    scored = [r for r in rows if r["outcome"] == "scored"]
    wiped = [r for r in rows if "lost the account" in (r["detail"] or "")]
    out = {"scored": len(scored), "unscored": sum(r["outcome"] == "unscored" for r in rows),
           "wiped_out": len(wiped),
           "beat_buy_and_hold": sum(float(r["total_return"]) > float(r["benchmark_return"]) for r in scored)}
    loss = {"cagr": -1.0, "max_drawdown": 1.0}
    for name in METRICS:
        values = [float(r[name]) for r in scored if r[name] != ""]
        if name in loss:
            values += [loss[name]] * len(wiped)
        out[name] = median(values) if values else None
    out["orders"] = median(int(r["orders"]) for r in scored) if scored else None
    return out


def event_returns(member: dict, snapshot: Path, calendar: Calendar, period: str, hold: int) -> dict:
    """Open-to-open adjusted returns over `hold` bars after each setup, and over every window."""
    path = snapshot / "prices" / f"{member['price_sha256']}.csv"
    checked_bytes(path, member["price_sha256"])
    bars = load_csv(path)
    signals = setup_signals(bars, calendar, period) or {}
    opens = [next(group) for _, group in groupby(bars, key=period_key(period))]
    adjusted = [bar.open * bar.adjusted_close / bar.close for bar in opens]
    forward = [adjusted[k + hold] / adjusted[k] - 1 for k in range(len(opens) - hold)]
    out = {"all": forward, "buy": [], "sell": []}
    for k, bar in enumerate(opens[:len(forward)]):
        if side := signals.get(bar.day):
            out[side].append((bar.day.year, forward[k]))
    return out


def pooled(events: list[dict], side: str, hold: int) -> dict:
    """Pool events across names; excess is each event minus its name's mean window return.

    Events cluster in market-wide selloffs and rallies, so the summary also reports the share
    of calendar years whose mean excess had the favorable sign.
    """
    returns, excess, names, windows = [], [], [], 0
    years: dict[int, list[float]] = {}
    for name in events:
        windows += len(name["all"])
        if not name[side] or not name["all"]:
            continue
        drift = fmean(name["all"])
        gaps = [r - drift for _, r in name[side]]
        returns += [r for _, r in name[side]]
        excess += gaps
        names.append(fmean(gaps))
        for (year, _), gap in zip(name[side], gaps):
            years.setdefault(year, []).append(gap)
    sign = -1 if side == "sell" else 1  # a sell setup pays off when the stock falls
    return {"events": len(returns), "names": len(names), "share_of_bars_held": len(returns) * hold / windows,
            "mean": fmean(returns), "median": median(returns),
            "hit_rate": fmean(sign * r > 0 for r in returns), "mean_excess": fmean(excess),
            "names_with_favorable_excess": fmean(sign * n > 0 for n in names),
            "years_with_favorable_excess": fmean(sign * fmean(g) > 0 for g in years.values()),
            "years": len(years)}


def run(snapshot: Path, output: Path, hold: int, execution: Execution, workers: int | None = None) -> dict:
    if output.exists():
        raise ValueError(f"output already exists: {output}")
    source = json.loads(checked_bytes(snapshot / "manifest.json", snapshot.name))
    calendar = Calendar.read(snapshot / "calendar.csv")
    members = [m for m in source["members"] if m["input_status"] in ("ready", "gapped")]
    output.mkdir(parents=True)
    jobs = list(product(PERIODS, MODES))
    with ProcessPoolExecutor(workers) as pool:
        replays = dict(pool.map(partial(run_mode, snapshot=snapshot, output=output, hold=hold,
                                        execution=execution), jobs))
        events = {period: list(pool.map(partial(event_returns, snapshot=snapshot, calendar=calendar,
                                                 period=period, hold=hold), members, chunksize=8))
                  for period in PERIODS}
    summary = {"hold": hold, "snapshot_sha256": snapshot.name, "execution": asdict(execution),
               "modes": {mode: dict(zip(("base", "on_buy", "on_sell"), MODES[mode])) for mode in MODES},
               "replays": {}, "events": {}}
    for period in PERIODS:
        for mode in MODES:
            summary["replays"][f"{period}-{mode}"] = summarize(replays[(period, mode)])
        summary["events"][period] = {side: pooled(events[period], side, hold) for side in ("buy", "sell")}
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    columns = ("symbol", "period", "mode", "outcome", "detail", "first_day", "last_day", "total_return",
               "benchmark_return", "cagr", "sharpe", "alpha", "beta", "max_drawdown", "orders")
    with (output / "metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, columns, extrasaction="ignore")
        writer.writeheader()
        for (period, mode), rows in replays.items():
            writer.writerows(dict(row, period=period, mode=mode) for row in rows)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hold", type=int, default=9, help="bars to hold after each setup")
    parser.add_argument("--workers", type=int)
    args = parser.parse_args()
    print(json.dumps(run(args.snapshot, args.output, args.hold, Execution(), args.workers), indent=2))


if __name__ == "__main__":
    main()
