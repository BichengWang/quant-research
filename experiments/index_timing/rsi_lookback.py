"""Compare Wilder RSI lookbacks for the stress reading, with train and validation only unless --holdout."""

import argparse
import hashlib
import json
import math
from decimal import Decimal

from .data import date_of, load_history
from .rules import INDICES, RULES, context_of, signal_of, timing_series

WINDOWS = {
    "train": ("1996-01-01", "2007-12-31"),
    "validation": ("2008-01-01", "2018-12-31"),
    "holdout": ("2019-01-01", "2026-11-20"),
}
LOOKBACKS = (2, 3, 5, 7, 14)
HORIZONS = (5, 21)
BLOCKS = (21, 63)
MATERIAL_PP = 0.20


def js_number(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if not math.isfinite(value):
        return "null"
    if value == 0:
        return "0"
    if float(value).is_integer() and abs(value) < 1e21:
        return str(int(value))
    text = repr(float(value))
    if "e" in text or "E" in text:
        mantissa, exponent_text = text.lower().split("e")
        exponent = int(exponent_text)
        if -6 <= exponent < 21:
            return format(Decimal(text), "f")
        return f"{mantissa}e{'+' if exponent >= 0 else '-'}{abs(exponent)}"
    return text


def digest(days, closes):
    days_text = ",".join(js_number(day) for day in days)
    closes_text = ",".join(js_number(close) for close in closes)
    return hashlib.sha256(f"[[{days_text}],[{closes_text}]]".encode()).hexdigest()


def wilder(closes, n):
    gain = 0.0
    loss = 0.0
    out = []
    for at, close in enumerate(closes):
        if at == 0:
            out.append(None)
            continue
        change = close - closes[at - 1]
        up = max(change, 0.0)
        down = max(-change, 0.0)
        if at <= n:
            gain += up / n
            loss += down / n
        else:
            gain = (gain * (n - 1) + up) / n
            loss = (loss * (n - 1) + down) / n
        out.append(None if at < n else (100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)))
    return out


def fit(ordered, hits):
    ordered.sort()
    if not (0 < hits < len(ordered) and ordered[hits - 1] < ordered[hits]):
        raise AssertionError("Training cutoff has a tie or no usable signals")
    return (ordered[hits - 1] + ordered[hits]) / 2


def mean(values):
    if not values:
        return None
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def forward(closes, at, h):
    return 100 * (closes[at + h] / closes[at] - 1)


def indices(dates, window, h):
    from_date, to_date = window
    out = []
    for at, date in enumerate(dates):
        if date >= from_date and at + h < len(dates) and dates[at + h] <= to_date:
            out.append(at)
    return out


def describe(positions, dates):
    return {"from": dates[positions[0]], "through": dates[positions[-1]], "sessions": len(positions)}


def gap(returns, flags):
    total = 0.0
    hit_sum = 0.0
    n = 0
    for index, value in enumerate(returns):
        total += value
        if flags[index]:
            n += 1
            hit_sum += value
    signal = hit_sum / n if n else None
    other = (total - hit_sum) / (len(returns) - n) if n < len(returns) else None
    uplift = None if signal is None or other is None else signal - other
    return {"n": n, "signal": signal, "other": other, "uplift": uplift}


def block_interval(returns, flags, baseline, block):
    n = len(returns)
    columns = [returns, flags, [returns[i] if flags[i] else 0 for i in range(n)]]
    if baseline is not None:
        columns.append(baseline)
        columns.append([returns[i] if baseline[i] else 0 for i in range(n)])
    prefix = []
    for column in columns:
        out = [0.0] * (2 * n + 1)
        for i in range(2 * n):
            out[i + 1] = out[i] + column[i % n]
        prefix.append(out)
    seed = 20261126
    estimates = []
    for _ in range(2000):
        total = 0.0
        hits = 0.0
        hit_sum = 0.0
        base_hits = 0.0
        base_sum = 0.0
        offset = 0
        while offset < n:
            seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
            start = math.floor(seed / 2 ** 32 * n)
            end = start + min(block, n - offset)
            total += prefix[0][end] - prefix[0][start]
            hits += prefix[1][end] - prefix[1][start]
            hit_sum += prefix[2][end] - prefix[2][start]
            if baseline is not None:
                base_hits += prefix[3][end] - prefix[3][start]
                base_sum += prefix[4][end] - prefix[4][start]
            offset += block
        if not hits or hits == n or (baseline is not None and (not base_hits or base_hits == n)):
            continue
        uplift = hit_sum / hits - (total - hit_sum) / (n - hits)
        base_gap = base_sum / base_hits - (total - base_sum) / (n - base_hits) if baseline is not None else 0
        estimates.append(uplift - base_gap)
    if len(estimates) < 1900:
        raise AssertionError("Too few usable block-bootstrap draws")
    estimates.sort()
    return [estimates[math.floor(q * len(estimates))] for q in (0.025, 0.975)]


def entries(flags):
    previous = -math.inf
    out = []
    for at, on in enumerate(flags):
        if not on:
            out.append(False)
            continue
        start = at - previous > 6
        previous = at
        out.append(start)
    return out


def factor(at, closes, regime, picks, baseline, intervals):
    flags = [picks[i] for i in at]
    starts = entries(picks)
    result = {"signalDays": sum(1 for flag in flags if flag), "episodes": sum(1 for i in at if starts[i])}
    for h in HORIZONS:
        returns = [forward(closes, i, h) for i in at]
        row = gap(returns, flags)
        independent = []
        last = -math.inf
        for i in at:
            if not starts[i] or i - last < h:
                continue
            independent.append(forward(closes, i, h))
            last = i
        row["entries"] = {
            "n": len(independent),
            "excessVsAll": mean(independent) - mean(returns) if independent else None,
        }
        regime_rows = {}
        for state in ("normal", "risk"):
            in_state = [j for j, i in enumerate(at) if regime[i] == state]
            entry = {"days": len(in_state)}
            entry.update(gap([returns[j] for j in in_state], [flags[j] for j in in_state]))
            regime_rows[state] = entry
        row["regime"] = regime_rows
        base = [baseline[i] for i in at] if baseline is not None else None
        if base is not None:
            row["deltaVsRsi2"] = row["uplift"] - gap(returns, base)["uplift"]
        if intervals:
            row["ci95"] = {str(block): block_interval(returns, flags, base, block) for block in BLOCKS}
        result[f"h{h}"] = row
    return result


def timing(at, closes, observed, picks):
    regime, conditions = observed["regime"], observed["conditions"]
    others = [flags for name, flags in conditions.items() if name != "oversold"]
    eligible = 0
    flag_flips = 0
    cell_flips = 0
    moves = {}
    for i in at:
        if regime[i] is None or any(flags[i] is None for flags in others):
            continue
        eligible += 1
        if picks[i] == conditions["oversold"][i]:
            continue
        flag_flips += 1
        count = sum(1 for flags in others if flags[i])
        if count >= 2:
            continue
        cell_flips += 1
        cell = moves.setdefault(f"{regime[i]}:{count}", {"up": [], "down": []})
        cell["up" if picks[i] else "down"].append(i)
    by_regime = {}
    for key, cell in moves.items():
        up, down = cell["up"], cell["down"]
        by_regime[key] = {
            "up": len(up),
            "down": len(down),
            "h21": [mean([forward(closes, i, 21) for i in up]), mean([forward(closes, i, 21) for i in down])],
            "h63": [mean([forward(closes, i, 63) for i in up]), mean([forward(closes, i, 63) for i in down])],
        }
    return {"eligible": eligible, "flagFlips": flag_flips, "cellFlips": cell_flips,
            "byRegimeAndOtherFlags": by_regime}


def training_values(sample, n):
    return [sample["rsi"][n][at] for at in sample["factorDates"]["train"]]


def build_results(data=None, holdout=False, soxx=False):
    windows = {name: tuple(bounds) for name, bounds in WINDOWS.items()}
    if soxx:
        instruments = [index for index in INDICES if index["symbol"] != "SOX"] + [{"symbol": "SOXX", "yahoo": "SOXX"}]
        windows["train"] = ("2003-01-01", windows["train"][1])
    else:
        instruments = INDICES
    through = windows["holdout" if holdout else "validation"][1]
    phases = list(windows)[:3 if holdout else 2]
    fixed = RULES["rsi2"]["bands"]["bullish"]["below"]

    market = {symbol: load_history(symbol, data, through) for symbol in ["^VIX", "^VXN"]}
    coverage = {}
    results = {}
    samples = []
    common_dates = None
    for symbol in ["^VIX", "^VXN"]:
        days, closes = market[symbol]["days"], market[symbol]["closes"]
        coverage[symbol] = {**describe(list(range(len(days))), [date_of(day) for day in days]),
                            "sha256": digest(days, closes)}
    for instrument in instruments:
        yahoo, symbol = instrument["yahoo"], instrument["symbol"]
        series = load_history(yahoo, data, through)
        days, closes = series["days"], series["closes"]
        dates = [date_of(day) for day in days]
        if dates[-1] != through:
            raise AssertionError(f"Missing cutoff close for {symbol}")
        analysis_dates = [date for date in dates if date >= windows["train"][0]]
        if common_dates is not None:
            if analysis_dates != common_dates:
                raise AssertionError(f"Calendar mismatch for {symbol}")
        else:
            common_dates = analysis_dates
        context = context_of(instrument, series, market)
        if len(context["suspect"]["ranges"]) != 0:
            raise AssertionError(f"Suspect closes for {symbol}")
        observed = timing_series(instrument, context, RULES)
        rsi2 = [RULES["rsi2"]["value"](context, at) for at in range(len(days))]
        if wilder(closes, 2) != rsi2:
            raise AssertionError("Sweep must reproduce deployed Wilder RSI(2)")
        baseline = [value is not None and signal_of(value, RULES["rsi2"]["bands"]) == "bullish" for value in rsi2]
        if observed["conditions"]["oversold"] != [None if rsi2[i] is None else baseline[i] for i in range(len(days))]:
            raise AssertionError("Production factor/timing mismatch")
        train = indices(dates, windows["train"], 21)
        hits = sum(1 for at in train if baseline[at])
        coverage[symbol] = {**describe(list(range(len(days))), dates), "sha256": digest(days, closes)}
        results[symbol] = {"thresholds": {}, "windows": {}}
        samples.append({
            "closes": closes,
            "baseline": baseline,
            "hits": hits,
            "symbol": symbol,
            "windows": results[symbol]["windows"],
            "dates": dates,
            "observedTiming": observed,
            "rsi": {n: (rsi2 if n == 2 else wilder(closes, n)) for n in LOOKBACKS},
            "factorDates": {phase: indices(dates, windows[phase], 21) for phase in phases},
            "timingDates": {phase: indices(dates, windows[phase], 63) for phase in phases[1:]},
        })

    pooled_hits = sum(sample["hits"] for sample in samples)
    shared_thresholds = None
    if soxx:
        shared_thresholds = {}
        for n in LOOKBACKS:
            if n == 2:
                shared_thresholds[n] = fixed
            else:
                ordered = [value for sample in samples for value in training_values(sample, n)]
                shared_thresholds[n] = fit(ordered, pooled_hits)

    for n in LOOKBACKS:
        training_hits = 0
        for sample in samples:
            closes = sample["closes"]
            baseline = sample["baseline"]
            hits = sample["hits"]
            symbol = sample["symbol"]
            windows_result = sample["windows"]
            dates = sample["dates"]
            observed = sample["observedTiming"]
            rsi = sample["rsi"]
            factor_dates = sample["factorDates"]
            timing_dates = sample["timingDates"]
            if n == 2:
                threshold = fixed
            elif shared_thresholds is not None:
                threshold = shared_thresholds[n]
            else:
                threshold = fit(training_values(sample, n), hits)
            results[symbol]["thresholds"][n] = threshold
            picks = baseline if n == 2 else [value is not None and value <= threshold for value in rsi[n]]
            count = sum(1 for at in factor_dates["train"] if picks[at])
            training_hits += count
            if shared_thresholds is None and count != hits:
                raise AssertionError(f"Training frequency mismatch for {symbol} RSI({n})")
            for phase in phases:
                at = factor_dates[phase]
                if phase not in windows_result:
                    windows_result[phase] = {**describe(at, dates), "factor": {}, "timing": {}}
                windows_result[phase]["factor"][n] = factor(
                    at, closes, observed["regime"], picks, None if n == 2 else baseline, phase != "train")
                if phase in timing_dates:
                    windows_result[phase]["timing"][n] = timing(timing_dates[phase], closes, observed, picks)
        if training_hits != pooled_hits:
            raise AssertionError(f"Pooled training frequency mismatch for RSI({n})")

    def rows(phase, n, h):
        return [results[instrument["symbol"]]["windows"][phase]["factor"][n][f"h{h}"] for instrument in instruments]

    ranking = []
    for n in LOOKBACKS[1:]:
        delta = mean([row["deltaVsRsi2"] for row in rows("validation", n, 5)])
        ranking.append({"n": n, "delta": delta})
    ranking.sort(key=lambda item: item["delta"], reverse=True)
    nominee = ranking[0]["n"]

    def clears(phase):
        primary = rows(phase, nominee, 5)
        baseline_rows = rows(phase, 2, 5)
        if not mean([row["deltaVsRsi2"] for row in primary]) >= MATERIAL_PP:
            return False
        if not sum(1 for row in primary if row["deltaVsRsi2"] > 0) >= 2:
            return False
        if phase == "holdout" and not sum(
                1 for row in primary if all(row["ci95"][str(block)][0] > 0 for block in BLOCKS)) >= 2:
            return False
        if not mean([row["deltaVsRsi2"] for row in rows(phase, nominee, 21)]) >= 0:
            return False
        return mean([row["entries"]["excessVsAll"] - baseline_rows[index]["entries"]["excessVsAll"]
                     for index, row in enumerate(primary)]) >= 0

    validation_pass = clears("validation")
    holdout_pass = clears("holdout") if holdout else None
    selected = nominee if validation_pass and holdout_pass else 2
    output = {
        "through": through,
        "coverage": coverage,
        "results": results,
        "ranking": ranking,
        "nominee": nominee,
        "validationPass": validation_pass,
        "holdoutPass": holdout_pass,
    }
    if soxx:
        output["sharedThresholds"] = shared_thresholds
        output["selected"] = selected if holdout else None
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", help="directory holding the downloaded CSV histories")
    parser.add_argument("--holdout", action="store_true", help="reveal the locked final window")
    parser.add_argument("--soxx", action="store_true", help="compare SPX, NDX and the SOXX ETF with shared cutoffs")
    args = parser.parse_args()
    print(json.dumps(build_results(args.data, args.holdout, args.soxx), indent=2))


if __name__ == "__main__":
    main()
