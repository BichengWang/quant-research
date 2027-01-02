"""Rebuild what followed each reading of the timing regime and its buy-side conditions."""

import argparse
import json
import math
import re
from datetime import UTC, datetime

from .data import date_of, load_history
from .rules import INDICES, PLANS, RULES, context_of, mean, timing_series

HORIZONS = (21, 63, 126, 252)
YEAR = 252
FROM = {"SPX": "1990-01-02", "NDX": "2001-01-23"}
# Runs of a state separated by at most this many other sessions are one episode.
BRIDGE = 5

# The exit block is a separate static study, carried through unchanged.
EXIT = {
    "index": "S&P 500 total return",
    "from": "1988-01-06",
    "to": "2026-11-20",
    "held": {"cagr": 0.1111, "vol": 0.178, "drawdown": -0.553},
    "rule": {"cagr": 0.095, "vol": 0.116, "drawdown": -0.202, "exits": 54, "boughtBackHigher": 48},
    "since1929": {"index": "S&P 500 price index, cash at 0%", "heldDrawdown": -0.862, "ruleDrawdown": -0.55},
}


def rounded(value, scale):
    if value is None or not math.isfinite(value):
        return None
    return math.floor(value * scale + 0.5) / scale


def r3(value):
    return rounded(value, 1e3)


def r4(value):
    return rounded(value, 1e4)


def forward(closes, returns, h):
    n = len(closes)
    change = [None] * n
    low = [None] * n
    vol = [None] * n
    for at in range(max(0, n - h)):
        change[at] = closes[at + h] / closes[at] - 1
        deepest = 0.0
        total = 0.0
        for step in range(1, h + 1):
            deepest = min(deepest, closes[at + step] / closes[at] - 1)
            total += returns[at + step]
        squares = 0.0
        for step in range(1, h + 1):
            squares += (returns[at + step] - total / h) ** 2
        low[at] = deepest
        vol[at] = math.sqrt(squares / (h - 1)) * math.sqrt(YEAR)
    return {"change": change, "low": low, "vol": vol}


def quantile(ordered, q):
    position = (len(ordered) - 1) * q
    below = math.floor(position)
    above = math.ceil(position)
    return ordered[below] + (ordered[above] - ordered[below]) * (position - below)


def summary(changes):
    if not changes:
        return {"mean": None, "median": None, "up": None, "p10": None, "worst": None}
    ordered = sorted(changes)
    return {
        "mean": r4(mean(ordered)),
        "median": r4(quantile(ordered, 0.5)),
        "up": r3(sum(1 for value in ordered if value > 0) / len(ordered)),
        "p10": r4(quantile(ordered, 0.1)),
        "worst": r4(ordered[0]),
    }


def episode_starts(state, label, inside):
    starts = []
    end = -math.inf
    for at in inside:
        if state[at] != label:
            continue
        if at - end - 1 > BRIDGE:
            starts.append(at)
        end = at
    return starts


def entry_starts(starts, changes, horizon):
    kept = []
    for start in starts:
        if changes[start] is not None and not (kept and start - kept[-1] < horizon):
            kept.append(start)
    return kept


def table(dates, closes, returns, state, labels, from_date):
    inside = [at for at, date in enumerate(dates) if date >= from_date]
    counted = [at for at in inside if state[at] is not None]
    outcomes = {h: forward(closes, returns, h) for h in HORIZONS}

    def eligible(h):
        return [at for at in counted if outcomes[h]["change"][at] is not None]

    def picks(label, h):
        sessions = eligible(h)
        return sessions if label == "all" else [at for at in sessions if state[at] == label]

    rows = {}
    for label in [name for name in labels if any(state[at] == name for at in counted)] + ["all"]:
        starts = None if label == "all" else episode_starts(state, label, inside)
        sessions = len(picks(label, 21))
        row = {"sessions": sessions, "share": r3(sessions / len(eligible(21)))}
        if starts is not None:
            row["episodes"] = len(starts)
        for h in HORIZONS:
            row[f"h{h}"] = summary([outcomes[h]["change"][at] for at in picks(label, h)])
        if starts is not None:
            entries = {}
            for h in HORIZONS:
                kept = entry_starts(starts, outcomes[h]["change"], h)
                entries[f"h{h}"] = {"n": len(kept), **summary([outcomes[h]["change"][at] for at in kept])}
            row["entries"] = entries
        low, vol = outcomes[63]["low"], outcomes[63]["vol"]
        within = picks(label, 63)
        row["drop63"] = r3(sum(1 for at in within if low[at] <= -0.1) / len(within))
        row["vol63"] = r3(mean([vol[at] for at in within]))
        rows[label] = row
    return rows


def build_evidence(data=None, through=None):
    market = {symbol: load_history(symbol, data, through) for symbol in ["^VIX", "^VXN"]}
    result = {
        "generated": datetime.now(UTC).strftime("%Y-%m-%d"),
        "through": None,
        "exit": EXIT,
    }
    for symbol in ["SPX", "NDX"]:
        instrument = next(index for index in INDICES if index["symbol"] == symbol)
        series = load_history(instrument["yahoo"], data, through)
        context = context_of(instrument, series, market)
        if context["suspect"]["ranges"]:
            raise ValueError(f"{symbol} has suspect closes; check the data first.")
        timing = timing_series(instrument, context, RULES)
        regime, conditions = timing["regime"], timing["conditions"]
        ids = list(conditions)
        met = []
        for at, state in enumerate(regime):
            if state is None or any(conditions[condition][at] is None for condition in ids):
                met.append(None)
            else:
                met.append(sum(1 for condition in ids if conditions[condition][at]))
        dates = [date_of(day) for day in series["days"]]
        closes, returns = context["closes"], context["returns"]
        from_date = FROM[symbol]
        cells_state = [None if count is None else f"{regime[at]}:{'2+' if count >= 2 else count}"
                       for at, count in enumerate(met)]
        count_state = [None if count is None else ("3+" if count >= 3 else str(count)) for count in met]
        regime_state = [None if count is None else regime[at] for at, count in enumerate(met)]
        result["through"] = dates[-1]
        result[symbol] = {
            "name": instrument["name"],
            "from": from_date,
            "dipTier": PLANS[symbol]["dip"],
            "cells": table(dates, closes, returns, cells_state,
                           ["normal:0", "normal:1", "normal:2+", "risk:0", "risk:1", "risk:2+"], from_date),
            "count": table(dates, closes, returns, count_state, ["0", "1", "2", "3+"], from_date),
            "regime": table(dates, closes, returns, regime_state, ["normal", "risk"], from_date),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", help="directory holding the downloaded CSV histories")
    parser.add_argument("--through", help="drop sessions after this date, YYYY-MM-DD")
    args = parser.parse_args()
    if args.through and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.through):
        parser.error("--through takes a date, YYYY-MM-DD.")
    print(json.dumps(build_evidence(args.data, args.through), indent=1))


if __name__ == "__main__":
    main()
