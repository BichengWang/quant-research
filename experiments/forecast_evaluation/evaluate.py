"""Score every ended TradingAgents forecast and trade the ratings, as one JSON file.

    python3 -m experiments.forecast_evaluation.evaluate --output data/forecast-evaluation/latest.json

It reads the public report index and Yahoo Finance daily bars. The Research Pages workflow publishes the file every
day, and the Evaluation page on altairworld.com shows it. Two views of the same ratings:

- The scorecard takes forecasts whose whole stated horizon has passed and compares them with chance (`skill.py`).
- The portfolio trades every rating as it was published, with the book of `experiments/altair_tradingagents`:
  in at the next open, replaced by a newer rating, out after 21 sessions, at most 5% of equity each, 10 bp a side.
"""

import argparse
import json
import math
import time
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from experiments.altair_tradingagents.study import (
    ALIASES,
    CAP,
    COST,
    HOLD_DAYS,
    MAX_LAG,
    Call,
    Series,
    Study,
    known_after,
    performance,
)
from experiments.forecast_evaluation import skill
from experiments.forecast_evaluation.forecasts import (
    CONFIDENCES,
    MARKET,
    RATINGS,
    Closes,
    parse_index,
    settle,
)
from quant_research.market import chart_bars, yahoo_chart

INDEX = "https://tradingagents-reports-cep.pages.dev/TradingAgents/"
FUNDS = ("SPY", "QQQ", "SOXX")
SCHEMA = 1  # the Evaluation page refuses a file with another number
WARMUP = timedelta(days=300)  # calendar days of prices before the first forecast, for beta and volatility
MIN_BOOK_DAYS = 20
MAX_MISSING = 0.05  # share of tickers that may lack prices before the run fails


def last_session_day(now=None):
    """The latest day whose New York session has surely closed."""
    now = (now or datetime.now(UTC)).astimezone(ZoneInfo("America/New_York"))
    return now.date() if now.hour >= 17 else now.date() - timedelta(days=1)


def read_index(url):
    request = urllib.request.Request(url, headers={"User-Agent": "quant-research-forecast-evaluation/1.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def load_market(tickers, start, end):
    """(closes with splits, adjusted bars) by ticker. Tickers Yahoo cannot serve are left out."""
    def one(ticker):
        for attempt in range(4):
            try:
                chart = yahoo_chart(ticker, start, end, events="div,splits")
                return ticker, chart, chart_bars(ticker, chart, start, end)
            except (OSError, ValueError, KeyError, TypeError) as error:
                problem = error
                time.sleep(2 ** attempt)
        print(f"no prices for {ticker}: {problem}")
        return ticker, None, None

    with ThreadPoolExecutor(6) as pool:
        loaded = [item for item in pool.map(one, tickers) if item[1]]
    missing = len(tickers) - len(loaded)
    if missing > MAX_MISSING * len(tickers) or not set(FUNDS) <= {t for t, _, _ in loaded}:
        raise SystemExit(f"prices are missing for {missing} of {len(tickers)} tickers")
    closes, series = {}, {}
    for ticker, chart, bars in loaded:
        zone = ZoneInfo(chart["meta"]["exchangeTimezoneName"])
        splits = [(datetime.fromtimestamp(s["date"], zone).date().toordinal(), s["numerator"] / s["denominator"])
                  for s in chart.get("events", {}).get("splits", {}).values()]
        closes[ticker] = Closes([b.day.toordinal() for b in bars], [b.close for b in bars], splits)
        series[ticker] = Series(bars)
    return closes, series


# ---------------------------------------------------------------- the portfolio

def rating_calls(forecasts):
    """Each model's ratings as tradable calls, known from when their report's run started."""
    return [Call(f.model, f.ticker, date.fromordinal(f.day), f.rating, f.price, f.target, f.model,
                 known_after(date.fromordinal(f.day), datetime.strptime(
                     f"{date.fromordinal(f.made):%Y%m%d}{f.made_at}", "%Y%m%d%H%M%S")))
            for f in forecasts if f.rating and f.ticker != MARKET and f.made - f.day <= MAX_LAG.days]


def consensus(calls):
    """One call per ticker and date: the side more than half of the models took, otherwise Hold.

    It can trade once the last of them is published.
    """
    groups, result = defaultdict(list), []
    for call in calls:
        groups[call.ticker, call.day].append(call)
    for (ticker, day), group in groups.items():
        rating = next((name for name, side in (("Overweight", 1), ("Underweight", -1))
                       if sum(c.side == side for c in group) * 2 > len(group)), "Hold")
        known = max(c.after for c in group)
        result.append(Call("all", ticker, day, rating, None, None, "all", known if known > day else None))
    return result


def track(returns):
    growth, peak, drop = [1.0], 1.0, 0.0
    for r in returns:
        growth.append(growth[-1] * (1 + r))
        peak = max(peak, growth[-1])
        drop = max(drop, 1 - growth[-1] / peak)
    average = sum(returns) / len(returns)
    deviation = math.sqrt(sum((r - average) ** 2 for r in returns) / len(returns))
    return {"growth": growth, "total": growth[-1] - 1, "volatility": deviation * math.sqrt(252),
            "sharpe": average / deviation * math.sqrt(252) if deviation else None, "drawdown": drop}


def portfolio(study, model):
    """The book after costs, beside each fund bought at the book's first open; None for a short life."""
    daily, trades = study.book(model, CAP)
    if len(daily) < MIN_BOOK_DAYS:
        return None
    daily = [d._replace(raw=d.raw - COST * d.turnover) for d in daily]
    stats = performance(daily, trades)
    lines = [{"name": "Ratings portfolio", **track([d.raw for d in daily])}]
    for fund in FUNDS:
        sessions = [study.prices[fund].sessions(d.day) for d in daily]
        if all(sessions):
            returns = [intraday if k == 0 else (1 + overnight) * (1 + intraday) - 1
                       for k, (overnight, intraday) in enumerate(sessions)]
            lines.append({"name": fund, **track(returns)})
    first = study.calendar.index(daily[0].day)
    return {"days": [str(d) for d in study.calendar[max(0, first - 1): first]] + [str(d.day) for d in daily], "lines": lines,
            "trades": len(trades), "positions": stats["positions"], "gross": stats["gross"], "net": stats["net"],
            "hold": stats["median_hold"], "beta": stats["beta_spy"], "alpha": stats["alpha_spy"], "alpha_t": stats["alpha_t"]}


# ---------------------------------------------------------------- the scorecard

def number(result):
    return result and {"value": result.value, "count": result.count, "low": result.low, "high": result.high}


def measure(name, result, reading):
    """One scorecard row: the result, what chance gives, and the 95% range of the difference."""
    against = isinstance(result, skill.AgainstChance)
    gap = result.excess if against else result
    return {"id": name, "count": gap.count if gap else 0, "value": result.actual if against else gap and gap.value,
            "chance": result.chance if against else 0, "low": gap and gap.low, "high": gap and gap.high, "reading": reading}


def scorecard(rows):
    results = {"rating_return": skill.rating_return(rows), "rating_spread": skill.rating_spread(rows),
               "hit_rate": skill.hit_rate(rows), "rank_correlation": skill.rank_correlation(rows),
               "target_hits": skill.target_hits(rows), "target_accuracy": skill.target_accuracy(rows)}
    gaps = [r.excess if isinstance(r, skill.AgainstChance) else r for r in results.values()]
    return [measure(name, result, reading) for (name, result), reading in zip(results.items(), skill.readings(gaps))]


def groups(rows, key, names=None):
    """Return, hit rate and targets for each group of forecasts, largest first unless `names` orders them."""
    found = defaultdict(list)
    for row in rows:
        found[key(row)].append(row)
    order = [n for n in names if n in found] if names else sorted(found, key=lambda n: (-len(found[n]), n))
    returns = [skill.rating_return(found[n]) for n in order]
    result = []
    for name, returned, reading in zip(order, returns, skill.readings(returns)):
        hits, targets = skill.hit_rate(found[name]), skill.target_hits(found[name])
        result.append({"name": name, "ended": len(found[name]), "return": number(returned), "reading": reading,
                       "hits": hits and [hits.actual, hits.chance], "targets": targets and [targets.actual, targets.chance]})
    return result


def rating_groups(rows):
    result = []
    for name in (*RATINGS, None):
        group = [row for row in rows if row.forecast.rating == name]
        measured = [row for row in group if row.daily]
        if group:
            result.append({"name": name, "ended": len(group), "return": number(skill.adjusted_return(group)),
                           "beat": sum(row.adjusted > 0 for row in measured) / len(measured) if measured else None})
    return result


def view(rows, book):
    return {"ended": len(rows), "scorecard": scorecard(rows), "portfolio": book,
            "sessions": [{"sessions": n, "return": number(result)} for n, result in skill.by_session(rows)],
            "ratings": rating_groups(rows),
            "confidence": groups(rows, lambda row: row.forecast.confidence, (*CONFIDENCES, None))}


def listed(row):
    f = row.forecast
    right = None if not row.side or not row.adjusted else (row.adjusted > 0) == (row.side > 0)
    return {"ticker": f.ticker, "model": f.model, "url": f.url, "date": str(date.fromordinal(f.day)),
            "end_date": str(date.fromordinal(row.end_day)), "horizon": f.horizon_text, "rating": f.rating, "start": row.start,
            "target": row.target, "end": row.end, "change": row.change, "adjusted": row.adjusted, "right": right,
            "reached": row.reached}


def rounded(value):
    """Six significant digits are more than any figure here supports."""
    if isinstance(value, float):
        return float(f"{value:.6g}")
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    return [rounded(v) for v in value] if isinstance(value, list) else value


def evaluate(forecasts, closes, series, end):
    settled, left_out = settle(forecasts, closes, end.toordinal() + 1)
    calls = [c for c in rating_calls(forecasts) if c.ticker in series]
    study = Study(calls + consensus(calls), series)
    models = sorted({f.model for f in forecasts})
    by_model = {m: [row for row in settled if row.forecast.model == m] for m in models}
    return rounded({
        "schema": SCHEMA, "generated": datetime.now(UTC).isoformat(timespec="seconds"), "through": str(study.calendar[-1]),
        "forecasts": len(forecasts), "first": str(date.fromordinal(min(f.day for f in forecasts))), "left_out": left_out,
        "rules": {"cap": CAP, "cost": COST, "hold": HOLD_DAYS},
        "all": {**view(settled, portfolio(study, "all")), "models": groups(settled, lambda row: row.forecast.model)},
        "models": {m: view(rows, portfolio(study, m)) for m, rows in by_model.items() if rows},
        "settled": [listed(row) for row in settled]})


def load_through(end, index=INDEX):
    """Share one download across evaluations; reports written after `end` are left out."""
    forecasts = [replace(f, model=ALIASES.get(f.model, f.model)) for f in parse_index(read_index(index))
                 if f.made <= end.toordinal()]
    start = date.fromordinal(min(f.day for f in forecasts)) - WARMUP
    closes, series = load_market(sorted({f.ticker for f in forecasts} | set(FUNDS)), start, end)
    return forecasts, closes, series


def evaluate_through(end, index=INDEX):
    """The evaluation as it stood at the close of `end`: reports written later are left out."""
    return evaluate(*load_through(end, index), end)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--track-record", type=Path, help="also write every rating with its result after 42 sessions")
    parser.add_argument("--index", default=INDEX, help="report index to read")
    parser.add_argument("--end", type=date.fromisoformat, default=last_session_day(), help="last price date (default: last close)")
    args = parser.parse_args()
    forecasts, closes, series = load_through(args.end, args.index)
    result = evaluate(forecasts, closes, series, args.end)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")
    if args.track_record:
        from experiments.forecast_evaluation.compare import write_track_record
        write_track_record(args.track_record, forecasts, closes, args.end, 42)
    print(f"{len(result['settled'])} ended of {result['forecasts']} forecasts through {result['through']}; left out {result['left_out']}")


if __name__ == "__main__":
    main()
