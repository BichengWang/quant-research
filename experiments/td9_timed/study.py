"""TD9 with a timed exit: act on a setup, hold for a fixed number of bars, then go back to cash.

Three strategies, one per signal direction, and the benchmark:

    long          buy setup  -> buy at the next open, sell `hold` bars later; otherwise cash
    short         sell setup -> short at the next open, buy back `hold` bars later; otherwise cash
    long-short    both of the above on one account
    buy-and-hold  buy at the first open and never sell (benchmark)

Each strategy replays every security of a frozen snapshot from cash with the engine's batch
replay (next-open fills, $1 fee, $0.01 slippage, gap-aware counts). Sizing "1x" puts 100% of
equity into each trade. The summary adds pooled event returns: the open-to-open return over
`hold` bars after each setup, against the same security's average return over every
`hold`-bar window.

A second stage reruns the strategies at `--target-beta` (default 1.0), using each security's
beta from its 1x replay, with two sizings:

    scaled      trade size x target / beta (long and buy-and-hold; a short has negative beta)
    with-stock  always hold (target - beta) x equity of the stock and run the strategy on top

No position exceeds `--max-leverage` (default 3) times equity, and borrowed cash pays
`--borrow-apr` (default 5% a year).

    python3 -m experiments.td9_timed.study <snapshot> --output data/reports/td9-timed
"""

import argparse
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import date
from functools import partial
from itertools import groupby, product
from pathlib import Path
from statistics import fmean, median

from quant_research.batch import replay, score, setup_signals
from quant_research.engine import Execution
from quant_research.market import load_csv
from quant_research.snapshot import Calendar, checked_bytes
from quant_research.td9 import Timed, period_key

PERIODS = ("daily", "weekly")
MODES = {  # exposure between trades, after a buy setup, after a sell setup (None ignores it)
    "long": (0.0, 1.0, None),
    "short": (0.0, None, -1.0),
    "long-short": (0.0, 1.0, -1.0),
    "buy-and-hold": (1.0, None, None),
}
METRICS = ("cagr", "sharpe", "sortino", "alpha", "beta", "max_drawdown")
SIZINGS = {  # beta-target sizing -> strategies it applies to
    "scaled": ("long", "buy-and-hold"),
    "with-stock": ("long", "short", "long-short"),
}


def run_mode(job, snapshot: Path, output: Path, hold: int, execution: Execution):
    period, mode = job
    base, on_buy, on_sell = MODES[mode]
    folder = output / f"{period}-{mode}"
    replay(snapshot, folder, period, Timed(hold, base, on_buy, on_sell), execution, allow_gaps=True)
    with (folder / "metrics.csv").open(newline="", encoding="utf-8") as file:
        return job, list(csv.DictReader(file))


def summarize(rows: list[dict]) -> dict:
    """Cross-sectional medians. An account that lost its equity counts as a -100% CAGR and a 100%
    drawdown; Sharpe, alpha and beta use the accounts that survived."""
    scored = [r for r in rows if r["outcome"] == "scored"]
    wiped = [r for r in rows if "lost the account" in (r.get("detail") or "")]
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


def rebeta(exposures: tuple, beta: float, sizing: str, target: float, cap: float) -> tuple[tuple, bool] | None:
    """Resize a strategy's exposures so its beta moves from `beta` toward `target`.

    scaled: multiply every exposure by target / beta; a strategy without positive beta cannot.
    with-stock: add (target - beta) of the stock to every exposure, i.e. run the strategy on
    top of a partial buy-and-hold position.
    No exposure may exceed `cap` times equity in either direction; the flag reports whether the
    cap bound, in which case the strategy falls short of the target beta.
    """
    if sizing == "scaled":
        if beta <= 0:
            return None
        largest = max(abs(v) for v in exposures if v is not None)
        scale = min(target / beta, cap / largest)
        return tuple(None if v is None else v * scale for v in exposures), scale < target / beta
    shifted = [None if v is None else v + target - beta for v in exposures]
    capped = tuple(None if v is None else max(-cap, min(cap, v)) for v in shifted)
    return capped, capped != tuple(shifted)


def rebeta_member(member: dict, betas: dict, snapshot: Path, calendar: Calendar, end: date, hold: int,
                  target: float, cap: float, execution: Execution) -> list[dict]:
    """Replay one name under each beta-target sizing, using its own beta from the 1x replay."""
    path = snapshot / "prices" / f"{member['price_sha256']}.csv"
    checked_bytes(path, member["price_sha256"])
    bars = load_csv(path)
    rows = []
    for period, (sizing, modes) in product(PERIODS, SIZINGS.items()):
        for mode in modes:
            beta = betas.get((period, mode))
            resized = None if beta is None else rebeta(MODES[mode], beta, sizing, target, cap)
            if resized is None:
                row, exposures, capped = dict(member, outcome="unscored", detail="no positive 1x beta"), None, None
            else:
                exposures, capped = resized
                row, _ = score(member, list(bars), calendar, end, period, Timed(hold, *exposures), execution, True)
            rows.append(dict(row, period=period, strategy=mode, sizing=sizing, beta_1x=beta, capped=capped,
                             exposures=None if exposures is None else json.dumps(exposures)))
    return rows


def run(snapshot: Path, output: Path, hold: int, execution: Execution, workers: int | None = None,
        target_beta: float = 1.0, max_leverage: float = 3.0) -> dict:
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
        betas = {m["symbol"]: {} for m in members}
        for (period, mode), rows in replays.items():
            for row in rows:
                if row["outcome"] == "scored" and row["beta"] and row["symbol"] in betas:
                    betas[row["symbol"]][(period, mode)] = float(row["beta"])
        rescaled = [row for rows in pool.map(
            partial(rebeta_member, snapshot=snapshot, calendar=calendar, end=date.fromisoformat(source["end"]),
                    hold=hold, target=target_beta, cap=max_leverage, execution=execution),
            members, [betas[m["symbol"]] for m in members], chunksize=4) for row in rows]
    summary = {"hold": hold, "snapshot_sha256": snapshot.name, "execution": asdict(execution),
               "strategies": {mode: dict(zip(("between_trades", "after_buy_setup", "after_sell_setup"),
                                             MODES[mode])) for mode in MODES},
               "replays": {}, "events": {},
               "beta_target": {"target": target_beta, "max_leverage": max_leverage,
                               "borrow_apr": execution.borrow_apr, "results": {}}}
    for period in PERIODS:
        for mode in MODES:
            summary["replays"][f"{period}-{mode}"] = summarize(replays[(period, mode)])
        summary["events"][period] = {side: pooled(events[period], side, hold) for side in ("buy", "sell")}
        for sizing, modes in SIZINGS.items():
            for mode in modes:
                rows = [r for r in rescaled if (r["period"], r["strategy"], r["sizing"]) == (period, mode, sizing)]
                result = summarize([{k: "" if v is None else str(v) for k, v in r.items()} for r in rows])
                result["no_beta"] = sum(r.get("detail") == "no positive 1x beta" for r in rows)
                used = [r["beta_1x"] for r in rows if r.get("exposures")]
                result["median_beta_1x"] = median(used) if used else None
                result["capped"] = sum(bool(r.get("capped")) for r in rows)
                largest = [max(abs(v) for v in json.loads(r["exposures"]) if v is not None)
                           for r in rows if r.get("exposures")]
                result["median_largest_position"] = median(largest) if largest else None
                summary["beta_target"]["results"][f"{period}-{mode}-{sizing}"] = result
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    columns = ("symbol", "period", "strategy", "sizing", "beta_1x", "exposures", "capped", "outcome", "detail",
               "first_day", "last_day", "total_return", "benchmark_return", "cagr", "sharpe", "sortino", "alpha",
               "beta", "max_drawdown", "orders")
    with (output / "metrics.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, columns, extrasaction="ignore")
        writer.writeheader()
        for (period, mode), rows in replays.items():
            writer.writerows(dict(row, period=period, strategy=mode, sizing="1x") for row in rows)
        writer.writerows(rescaled)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--hold", type=int, default=9, help="bars to hold after each setup")
    parser.add_argument("--workers", type=int)
    parser.add_argument("--target-beta", type=float, default=1.0, help="beta the rescaled replays aim for")
    parser.add_argument("--borrow-apr", type=float, default=0.05, help="annual rate on borrowed cash")
    parser.add_argument("--max-leverage", type=float, default=3.0,
                        help="largest exposure, long or short, as a multiple of equity")
    args = parser.parse_args()
    summary = run(args.snapshot, args.output, args.hold, Execution(borrow_apr=args.borrow_apr), args.workers,
                  args.target_beta, args.max_leverage)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
