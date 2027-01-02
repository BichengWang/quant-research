"""Independent check of the TradingAgents backtest, written from the execution rules alone.

`simulate` keeps a cash balance and signed share counts. It never calls `Study.book`; it reads raw
daily bars and applies the rules in the study's "How the strategy trades" section:

    at each open   mark holdings to the open, then trade every position to side x equity / max(N, 1 / cap)
                   of shares at the open price. The calls in force are, per ticker, the newest call whose
                   entry (the first trading day after its analysis date and its publication) has come and that is under 21
                   sessions old; Hold closes.
    at each close  mark to the close, then sell at the close every position on its 21st session.

Daily returns come from equity. The return against the universe subtracts the equal-weight basket's move
times the book's net exposure at the start of each session. Every traded dollar is summed.

`python3 -m experiments.altair_tradingagents.verify` replays every family and model book of the
published page this way (capped, equal weight and a day late) and compares each daily return and position
count (to 1e-9), every trade's side and dates, and the total traded value with `Study.book`; then the
published headline figures with the replay; then each model's per-call 21-day alpha recomputed from
prices. It exits 1 on any mismatch.
"""

import argparse
import bisect
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from experiments.altair_tradingagents import study as S
from quant_research.market import load_csv

TOLERANCE = 1e-9  # per-day returns and traded value, engine against replay
CSV_TOLERANCE = 2e-6  # published figures are rounded to six significant digits


def adjusted(bars):
    """day -> (open, close), adjusted for splits and dividends."""
    return {b.day: (b.open * b.adjusted_close / b.close, b.adjusted_close) for b in bars}


def simulate(calls, bars, cap=None, delay=0, hold=S.HOLD_DAYS, benchmark=S.BENCHMARK):
    """Replay one book with shares and cash.

    Returns rows (day, return vs universe, unhedged return, positions held during the day), trades
    (ticker, side, entry day, exit day, "open" or "close") and the total traded value as a share of equity.
    """
    prices = {t: adjusted(b) for t, b in bars.items()}
    days = {t: sorted(p) for t, p in prices.items()}
    position_of = {t: {d: i for i, d in enumerate(ds)} for t, ds in days.items()}
    universe = [t for t in prices if t != benchmark]
    floor = round(1 / cap) if cap else 1
    schedule = defaultdict(list)  # ticker -> [(entry day index, side)] in call order
    # Two reports can come into force at one open; the later analysis date wins.
    for entry, _, ticker, side in sorted((bisect.bisect_right(days[c.ticker], c.after) + delay, c.day, c.ticker, c.side)
                                         for c in calls):
        if entry < len(days[ticker]):
            schedule[ticker].append((entry, side))
    cash, shares, opened, entries_held = 1.0, {}, {}, {}
    last_close, rows, trades, traded = {}, [], [], 0.0

    for day in days[benchmark]:
        start = cash + sum(q * last_close[t] for t, q in shares.items())
        net_close = sum(q * last_close[t] for t, q in shares.items()) / start
        overnight = [prices[t][day][0] / last_close[t] - 1 for t in universe if day in prices[t] and t in last_close]
        intraday = [prices[t][day][1] / prices[t][day][0] - 1 for t in universe if day in prices[t]]
        u_on = sum(overnight) / len(overnight) if overnight else 0.0
        u_id = sum(intraday) / len(intraday)
        at_open = cash + sum(q * prices[t][day][0] for t, q in shares.items())
        targets = {}
        for ticker, entries in schedule.items():
            i = position_of[ticker].get(day)
            if i is None:
                continue
            in_force = [(e, side) for e, side in entries if e <= i]
            if in_force and in_force[-1][1] and i - in_force[-1][0] < hold:
                targets[ticker] = in_force[-1]
        size = at_open / max(len(targets), floor)
        for ticker in set(shares) | set(targets):
            price = prices[ticker][day][0]
            old = shares.pop(ticker, 0.0)
            new = targets[ticker][1] * size / price if ticker in targets else 0.0
            if old and (not new or (old > 0) != (new > 0)):
                trades.append((ticker, 1 if old > 0 else -1, opened.pop(ticker), day, "open"))
            if new and (not old or (old > 0) != (new > 0)):
                opened[ticker] = day
            traded += abs(new - old) * price / at_open
            cash -= (new - old) * price
            if new:
                shares[ticker] = new
                entries_held[ticker] = targets[ticker][0]
        net_open = sum(q * prices[t][day][0] for t, q in shares.items()) / at_open
        at_close = cash + sum(q * prices[t][day][1] for t, q in shares.items())
        raw_on, raw_id = at_open / start - 1, at_close / at_open - 1
        if shares or rows:
            rows.append((day, (1 + raw_on - net_close * u_on) * (1 + raw_id - net_open * u_id) - 1,
                         (1 + raw_on) * (1 + raw_id) - 1, len(targets)))
        for ticker in [t for t in shares if position_of[t][day] - entries_held[t] == hold - 1]:  # 21st session
            price = prices[ticker][day][1]
            trades.append((ticker, 1 if shares[ticker] > 0 else -1, opened.pop(ticker), day, "close"))
            traded += abs(shares[ticker]) * price / at_close
            cash += shares.pop(ticker) * price
        last_close.update({t: p[day][1] for t, p in prices.items() if day in p})
    while rows and not rows[-1][3] and not rows[-1][2]:  # flat days after the last position
        rows.pop()
    trades += [(t, 1 if q > 0 else -1, opened[t], days[benchmark][-1], "close") for t, q in shares.items()]
    return rows, sorted(trades), traded


def compare(name, engine, replay):
    """Differences between Study.book and simulate for one book; empty when they agree."""
    (daily, trades), (rows, replay_trades, traded) = engine, replay
    if [d.day for d in daily] != [r[0] for r in rows]:
        return [f"{name}: book days differ ({len(daily)} against {len(rows)})"]
    problems = []
    worst = max(max(abs(d.universe - r[1]), abs(d.raw - r[2])) for d, r in zip(daily, rows))
    if worst > TOLERANCE:
        problems.append(f"{name}: daily returns differ by up to {worst:.2e}")
    if [d.positions for d in daily] != [r[3] for r in rows]:
        problems.append(f"{name}: open-position counts differ")
    engine_trades = sorted((t["ticker"], t["side"], t["entry"], t["exit"], t["exit_at"]) for t in trades)
    if engine_trades != replay_trades:
        differ = sorted(set(replay_trades) ^ set(engine_trades))
        problems.append(f"{name}: {len(differ)} trades differ, e.g. {differ[:2]}")
    turnover = sum(d.turnover for d in daily)
    if abs(turnover - traded) > TOLERANCE * max(1.0, traded):
        problems.append(f"{name}: traded value {turnover:.9f} against {traded:.9f}")
    return problems


def per_call_alpha(calls, bars, horizon=21):
    """Mean of side x (stock's return - equal-weight universe's buy-and-hold return) over `horizon` sessions."""
    prices = {t: adjusted(b) for t, b in bars.items()}
    days = {t: sorted(p) for t, p in prices.items()}
    universe = [t for t in prices if t != S.BENCHMARK]
    values = []
    for call in calls:
        own = days[call.ticker]
        entry = bisect.bisect_right(own, call.after)
        if not call.side or entry + horizon - 1 >= len(own):
            continue
        first, last = own[entry], own[entry + horizon - 1]
        stock = prices[call.ticker][last][1] / prices[call.ticker][first][0] - 1
        basket = [prices[t][last][1] / prices[t][first][0] - 1 for t in universe
                  if first in prices[t] and last in prices[t]]
        values.append(call.side * (stock - sum(basket) / len(basket)))
    return sum(values) / len(values) if values else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--page", type=Path, default=S.PAGE, help="folder of result files to check")
    args = parser.parse_args()
    end = date.fromisoformat(json.loads((args.page / "summary.json").read_text())["price_end"])
    calls = S.load_calls(S.HERE / "decisions.csv")
    start = min(c.day for c in calls) - timedelta(days=14)
    bars = {path.stem: [b for b in load_csv(path) if start <= b.day <= end]
            for path in (S.PRICES / end.isoformat()).glob("*.csv")}
    prices = {t: S.Series(b) for t, b in bars.items()}
    family_calls, _ = S.frontier_calls(calls)
    fields = {(S.CAP, 0): "capped_vs_universe", (None, 0): "equal_vs_universe", (S.CAP, 1): "capped_late"}
    problems, books = [], 0
    for level, level_calls, published in (("family", family_calls, "families.csv"), ("model", calls, "models.csv")):
        study = S.Study(level_calls, prices)
        by_name = defaultdict(list)
        for call in level_calls:
            by_name[call.model].append(call)
        with (args.page / published).open(newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                name = row["model"]
                for (cap, delay), field in fields.items():
                    replay = simulate(by_name[name], bars, cap, delay)
                    problems += compare(f"{level} {name} cap={cap} delay={delay}", study.book(name, cap, delay), replay)
                    books += 1
                    total = math.prod(1 + r[1] for r in replay[0]) - 1
                    if abs(total - float(row[field])) > CSV_TOLERANCE * max(1.0, 10 * abs(total)):
                        problems.append(f"{level} {name}: {field} published {row[field]}, replayed {total:.6g}")
                    if field == "capped_vs_universe":
                        unhedged = math.prod(1 + r[2] for r in replay[0]) - 1
                        turnover_year = replay[2] / len(replay[0]) * 252
                        if abs(unhedged - float(row["capped_unhedged"])) > CSV_TOLERANCE * max(1.0, 10 * abs(unhedged)):
                            problems.append(f"{level} {name}: unhedged published {row['capped_unhedged']}, "
                                            f"replayed {unhedged:.6g}")
                        if abs(turnover_year / float(row["capped_turnover_year"]) - 1) > 1e-5:
                            problems.append(f"{level} {name}: turnover published {row['capped_turnover_year']}, "
                                            f"replayed {turnover_year:.6g}")
                if level == "model" and row["alpha_universe_21d"]:
                    alpha = per_call_alpha(by_name[name], bars)
                    if abs(alpha - float(row["alpha_universe_21d"])) > CSV_TOLERANCE:
                        problems.append(f"model {name}: per-call alpha published {row['alpha_universe_21d']}, "
                                        f"recomputed {alpha:.6g}")
    for problem in problems:
        print("MISMATCH", problem)
    print(f"Replayed {books} books with shares and cash: {'all agree' if not problems else f'{len(problems)} mismatches'}.")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
