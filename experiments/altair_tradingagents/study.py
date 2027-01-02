"""Backtest the ratings that each TradingAgents model publishes on altairworld.com.

Steps:

    fetch   every model's final decision for every covered ticker and analysis date, through
            Altair's free public MCP endpoint, into a frozen CSV
    run     replay the frozen decisions on Yahoo Finance daily bars and write the results

Ratings map to a direction: Overweight or Buy is long, Underweight or Sell is short, Hold is flat.
Every call is entered at the open of the first trading day after its analysis date. Returns are
measured against SPY and against the equal-weight average of the covered tickers ("universe").

    per call  each call held exactly `horizon` trading days on its own, overlapping calls included
    book      each model's latest rating per ticker, rebalanced daily; a position closes when the model
              flips the rating or moves it to Hold, or HOLD_DAYS trading days after its last
              same-direction rating. Equal weight splits the book evenly across open positions;
              capped gives each position at most CAP of the book and leaves the rest in cash. No costs.
    family    the same tests on each model family (Claude, GPT, Gemini, GLM) as one forecaster that
              always uses its frontier model: when several of a family's models rated one ticker on
              one date, the call of the highest version wins, then the higher reasoning effort.

    python3 -m experiments.altair_tradingagents.study refresh   # fetch, run, rebuild the page; prints what moved
    python3 -m experiments.altair_tradingagents.study fetch     # only download the decisions
    python3 -m experiments.altair_tradingagents.study run       # replay decisions.csv through the last published price date
    python3 -m experiments.altair_tradingagents.study check     # fail if the article's tables differ from the result files

`run` writes the page folder and regenerates every table in the article: each table directly follows
the paragraph that links its CSV. The prose around them is written by hand.
"""

import argparse
import bisect
import csv
import json
import math
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict, namedtuple
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from datetime import time as time_of_day
from html import escape
from pathlib import Path
from statistics import NormalDist, fmean, median, pstdev, pvariance, stdev

from quant_research.market import fetch_yahoo, load_csv, save_csv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PAGE = ROOT / "pages/research/altair-tradingagents"
ARTICLE = ROOT / "docs/spikes/altair-tradingagents.md"
PRICES = ROOT / "data/altair-tradingagents"  # one folder of daily bars per price end date
ENDPOINT = "https://altairworld.com/mcp/free"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json, text/event-stream",
    # Cloudflare in front of the endpoint rejects the default Python-urllib agent.
    "User-Agent": "quant-research-altair-study/1.0",
}
FIELDS = ("ticker", "date", "model", "rating", "current_price", "price_target", "confidence", "time_horizon", "url")
SCORES = {"Buy": 2, "Overweight": 1, "Hold": 0, "Underweight": -1, "Sell": -2}
ALIASES = {"gpt-5.5": "gpt-5-5", "fable-5-2": "claude-fable-5-2"}  # one model published under two names
BENCHMARK = "SPY"
HOLD_DAYS = 21
MAX_LAG = timedelta(days=3)  # a report written later than this after its analysis date could have seen the outcome
MARKET_OPEN = time_of_day(6, 30)  # 09:30 in New York, in the Pacific time that run folders are stamped in
HORIZONS = (10, 21)
MIN_CALLS = 40  # directional calls a model needs to be reported
MIN_DATE_CALLS = 8  # rated tickers a date needs for a rank correlation
MIN_PAIRS = 30  # shared calls a head-to-head needs
BOOTSTRAP = 2000
BLOCK = 5  # trading days per block in the information-ratio bootstrap
CAP = 0.05  # largest share of a capped book in one position
EFFORT = {"high": 1, "xhigh": 2}  # reasoning-effort suffixes in model names
DETAILS = 3  # models with the best capped books that get trade lists in the report
COST = 0.001  # cost per side, as a share of traded value, for the after-costs figure (10 bp)
# One day of a book: returns vs the universe, vs SPY and unhedged; SPY's own return; exposures; traded value.
Day = namedtuple("Day", "day universe spy raw market gross net positions turnover")


# ---------------------------------------------------------------- fetch

def call_tool(name, arguments, attempts=4):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}}).encode()
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(ENDPOINT, data=body, headers=HEADERS, method="POST")
            with urllib.request.urlopen(request, timeout=90) as response:
                text = response.read().decode("utf-8")
                if "text/event-stream" in response.headers.get("Content-Type", ""):
                    text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
            break
        except (urllib.error.URLError, OSError, IndexError):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)
    result = json.loads(text)["result"]
    if result.get("isError"):
        raise RuntimeError(f"{name} {arguments}: {result['content'][0]['text']}")
    return result["structuredContent"]


def analysis_dates(ticker):
    reports = []
    while True:
        page = call_tool("list_research_reports", {"ticker": ticker, "limit": 100, "offset": len(reports)})
        reports += page["reports"]
        if len(reports) >= page["total"] or not page["reports"]:
            return sorted({row["date"] for row in reports})


def fetch(output: Path, workers: int):
    tickers = sorted(row["ticker"] for row in call_tool("list_research_reports", {"ticker": "-", "limit": 1})["tickers"])
    with ThreadPoolExecutor(workers) as pool:
        jobs = [(t, d) for t, dates in zip(tickers, pool.map(analysis_dates, tickers)) for d in dates]
        results = pool.map(lambda job: call_tool("get_research_decisions", {"ticker": job[0], "date": job[1]}), jobs)
        rows = [(t, d, x.get("model"), x.get("rating"), x.get("currentPrice"), x.get("priceTarget"),
                 x.get("confidence"), x.get("timeHorizon"), x.get("url"))
                for (t, d), result in zip(jobs, results) for x in result["decisions"]]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"{len(rows)} decisions for {len(tickers)} tickers and {len(jobs)} ticker-dates -> {output}")


# ---------------------------------------------------------------- data

@dataclass(frozen=True, slots=True)
class Call:
    model: str
    ticker: str
    day: date
    rating: str
    price: float | None
    target: float | None
    source: str  # the model that published the call; `model` can be its family
    known: date | None = None  # the last day whose open came before the report existed, when after `day`

    @property
    def score(self):
        return SCORES[self.rating]

    @property
    def after(self):
        """The call can trade from the first open after this day."""
        return self.known or self.day

    @property
    def side(self):
        return (self.score > 0) - (self.score < 0)

    @property
    def uplift(self):
        return self.target / self.price - 1 if self.price and self.target else None


def number(text):
    match = re.search(r"\d[\d,]*\.?\d*", text or "")
    return float(match.group().replace(",", "")) if match else None


def published(url):
    """When the report's run started, from its folder name `<analysis date>_<model>_<date>_<time>`."""
    match = re.search(r"_(\d{8}_\d{6})/complete_report/?$", url or "")
    return datetime.strptime(match[1], "%Y%m%d_%H%M%S") if match else None


def known_after(day, moment):
    """The last day whose open passed before `moment`, or None if that is not after the analysis date `day`."""
    known = moment.date() if moment.time() >= MARKET_OPEN else moment.date() - timedelta(days=1)
    return known if known > day else None


def load_calls(path: Path):
    """Calls with a known rating, the first per model, ticker and date (the server lists reruns after).

    Reports written more than MAX_LAG after their analysis date are left out.
    """
    calls, seen = [], set()
    with path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            model = ALIASES.get(row["model"], row["model"])
            key = (model, row["ticker"], row["date"])
            if row["rating"] not in SCORES or key in seen:
                continue
            day, moment = date.fromisoformat(row["date"]), published(row["url"])
            if moment and moment.date() - day > MAX_LAG:
                continue
            seen.add(key)
            calls.append(Call(model, row["ticker"], day, row["rating"], number(row["current_price"]),
                              number(row["price_target"]), model, moment and known_after(day, moment)))
    return calls


def family(model):
    return model.split("-")[0]


def frontier_calls(calls):
    """One call per family, ticker and date: the highest version, then effort, then the newer model."""
    debut = {}
    for call in sorted(calls, key=lambda c: c.day):
        debut.setdefault(call.model, call.day)

    def rank(model):
        parts = model.split("-")[1:]
        version = tuple(int(p) for p in parts if p.isdigit())
        return version, max((EFFORT.get(p, 0) for p in parts), default=0), debut[model], model

    chosen = {}
    for call in calls:
        key = (family(call.model), call.ticker, call.day)
        if key not in chosen or rank(call.model) > rank(chosen[key].model):
            chosen[key] = call
    return [replace(call, model=family(call.model)) for call in chosen.values()], len(calls) - len(chosen)


class Series:
    """Adjusted daily opens and closes of one security."""

    def __init__(self, bars):
        self.days = [b.day for b in bars]
        self.open = [b.open * b.adjusted_close / b.close for b in bars]
        self.close = [b.adjusted_close for b in bars]
        self.index = {d: i for i, d in enumerate(self.days)}

    def sessions(self, day):
        """(overnight, intraday) returns on `day`: previous close to open, open to close; None without a bar."""
        i = self.index.get(day)
        if i is None:
            return None
        return (self.open[i] / self.close[i - 1] - 1 if i else None), self.close[i] / self.open[i] - 1


def load_prices(tickers, cache: Path, start: date, end: date):
    def one(ticker):
        path = cache / f"{ticker}.csv"
        if path.exists():
            bars = load_csv(path)
        else:
            bars = fetch_yahoo(ticker, start, end)
            save_csv(path, bars)
        return ticker, Series([b for b in bars if start <= b.day <= end])

    with ThreadPoolExecutor(8) as pool:
        return dict(pool.map(one, sorted(tickers)))


# ---------------------------------------------------------------- analysis

class Study:
    def __init__(self, calls, prices):
        self.prices = prices
        self.universe = [t for t in prices if t != BENCHMARK]
        self.spy = prices[BENCHMARK]
        self.calendar = self.spy.days
        self.calls = []
        for call in calls:
            series = prices[call.ticker]
            entry = bisect.bisect_right(series.days, call.after)
            if entry < len(series.days):
                self.calls.append((call, entry))
        self.by_model = defaultdict(list)
        for call, entry in self.calls:
            self.by_model[call.model].append((call, entry))
        self._window = {}
        self.universe_session = {}  # day -> equal-weight universe (overnight, intraday) return
        for day in self.calendar:
            legs = [leg for t in self.universe if (leg := prices[t].sessions(day))]
            overnight = [o for o, _ in legs if o is not None]
            self.universe_session[day] = (fmean(overnight) if overnight else 0.0, fmean(i for _, i in legs))

    def window(self, start, stop):
        """Equal-weight universe buy-and-hold from the open of `start` to the close of `stop`."""
        if (start, stop) not in self._window:
            values = []
            for t in self.universe:
                s = self.prices[t]
                if start in s.index and stop in s.index:
                    values.append(s.close[s.index[stop]] / s.open[s.index[start]] - 1)
            self._window[start, stop] = fmean(values)
        return self._window[start, stop]

    def forward(self, call, entry, horizon):
        """(raw, vs SPY, vs universe) return of a call held `horizon` trading days, or None if unfinished."""
        series = self.prices[call.ticker]
        stop = entry + horizon - 1
        if stop >= len(series.days):
            return None
        start_day, stop_day = series.days[entry], series.days[stop]
        raw = series.close[stop] / series.open[entry] - 1
        spy = self.spy.close[self.spy.index[stop_day]] / self.spy.open[self.spy.index[start_day]] - 1
        return raw, raw - spy, raw - self.window(start_day, stop_day)

    def per_call(self, model, horizon, seed=0):
        rows = [(c, f) for c, e in self.by_model[model] if (f := self.forward(c, e, horizon))]
        directional = [(c, f) for c, f in rows if c.side]
        if len(directional) < MIN_CALLS:
            return None
        by_date = defaultdict(list)
        for c, f in directional:
            by_date[c.day].append(c.side * f[2])
        bulls = [f[2] for c, f in rows if c.side > 0]
        bears = [f[2] for c, f in rows if c.side < 0]
        groups = defaultdict(list)
        for c, f in rows:
            groups[c.day].append((c.score, f[2]))
        correlations = [spearman(*zip(*g)) for g in groups.values()
                        if len(g) >= MIN_DATE_CALLS and len({s for s, _ in g}) > 1]
        low, high = bootstrap(by_date, seed)
        return {
            "calls": len(directional), "dates": len(by_date),
            "alpha_spy": fmean(c.side * f[1] for c, f in directional),
            "alpha_universe": fmean(c.side * f[2] for c, f in directional),
            "ci_low": low, "ci_high": high,
            "hit_rate": fmean(c.side * f[2] > 0 for c, f in directional),
            "bull_minus_bear": fmean(bulls) - fmean(bears) if len(bulls) >= 5 and len(bears) >= 5 else None,
            "rank_correlation": fmean(correlations) if correlations else None,
            "ic_ir": fmean(correlations) / stdev(correlations) if len(correlations) > 2 and stdev(correlations) else None,
            "ic_t": (fmean(correlations) / stdev(correlations) * math.sqrt(len(correlations))
                     if len(correlations) > 2 and stdev(correlations) else None),
            "ic_positive": fmean(c > 0 for c in correlations) if correlations else None,
        }

    def book(self, model, cap=None, delay=0):
        """Daily returns of a model's long/short book and the trades behind them.

        A day has two sessions. Overnight (previous close to open) carries the positions held at the previous
        close; intraday (open to close) holds the positions of the calls in force. A call takes effect at the
        open of the first trading day after both its analysis date and its publication (`delay` days later still), so a flip or a Hold
        closes the old position at that open. A position HOLD_DAYS sessions after the call that opened or last
        renewed it closes at that session's close, even if a new call arrives the next morning. At each open
        every position is traded to 1 / max(N, 1 / cap) of equity; between opens it holds its shares, so its
        weight drifts with its price and the book's equity. Days between the first and last position with
        nothing held count as flat days.
        """
        floor = round(1 / cap) if cap else 1
        calls = defaultdict(list)  # ticker -> [(entry index, call)], oldest first
        for call, entry in sorted(self.by_model[model], key=lambda ce: (ce[1], ce[0].day)):
            if entry + delay < len(self.prices[call.ticker].days):
                calls[call.ticker].append((entry + delay, call))
        starts = {t: [e for e, _ in items] for t, items in calls.items()}
        # held: ticker -> (side, signed weight at the last close, entry index of the call in force)
        held, pending, daily, trades, open_trades = {}, 0.0, [], [], {}

        def update(trade, signed, r, u, s):
            side = trade["side"]
            trade["growth"] *= 1 + side * r
            trade["growth_universe"] *= 1 + side * (r - u)
            trade["growth_spy"] *= 1 + side * (r - s)
            trade["points"] += signed * (r - u)

        for day in self.calendar:
            current, carried = {}, {}
            for ticker, items in calls.items():
                i = self.prices[ticker].index.get(day)
                k = -1 if i is None else bisect.bisect_right(starts[ticker], i) - 1
                if k < 0:
                    continue
                entry, call = items[k]
                if call.side and i - entry < HOLD_DAYS:
                    current[ticker] = (call.side, entry, call if i == entry else None)
                if ticker in held and i - held[ticker][2] < HOLD_DAYS:  # not timed out at yesterday's close
                    carried[ticker] = held[ticker]
            for ticker in [t for t in open_trades if t not in carried]:  # timed out at yesterday's close
                trades.append(open_trades.pop(ticker))
                pending += abs(held[ticker][1])
            u_on, u_id = self.universe_session[day]
            s_on, s_id = self.spy.sessions(day)
            s_on = s_on or 0.0
            if not carried and not current:
                held = {}
                if daily:  # a flat day inside the book's life; trailing ones are trimmed below
                    daily.append(Day(day, 0.0, 0.0, 0.0, (1 + s_on) * (1 + s_id) - 1, 0.0, 0.0, 0, pending))
                    pending = 0.0
                continue
            overnight, into_open = [0.0, 0.0, 0.0], {}  # vs universe, vs SPY, unhedged
            for ticker, (side, signed, _) in carried.items():
                r = self.prices[ticker].sessions(day)[0]
                overnight = [overnight[0] + signed * (r - u_on), overnight[1] + signed * (r - s_on),
                             overnight[2] + signed * r]
                into_open[ticker] = signed * (1 + r)
                update(open_trades[ticker], signed, r, u_on, s_on)
                if current.get(ticker, (0,))[0] != side:  # closed or flipped at the open
                    trade = open_trades.pop(ticker)
                    trade["exit"], trade["exit_at"] = day, "open"
                    trades.append(trade)
            into_open = {t: w / (1 + overnight[2]) for t, w in into_open.items()}  # signed weights at the open
            weight = 1 / max(len(current), floor)
            target = {t: side * weight for t, (side, _, _) in current.items()}
            turnover = pending + sum(abs(target.get(t, 0.0) - into_open.get(t, 0.0)) for t in target.keys() | into_open.keys())
            pending = 0.0
            intraday, moves = [0.0, 0.0, 0.0], {}
            for ticker, (side, _, call) in current.items():
                r = self.prices[ticker].sessions(day)[1]
                signed = target[ticker]
                intraday = [intraday[0] + signed * (r - u_id), intraday[1] + signed * (r - s_id),
                            intraday[2] + signed * r]
                moves[ticker] = r
                trade = open_trades.setdefault(ticker, {
                    "model": model, "ticker": ticker, "side": side, "entry": day, "days": 0, "ratings": [],
                    "growth": 1.0, "growth_universe": 1.0, "growth_spy": 1.0, "points": 0.0, "weight": 0.0})
                if call:
                    trade["ratings"].append((call.day, call.rating, call.source))
                update(trade, signed, r, u_id, s_id)
                trade["exit"], trade["exit_at"] = day, "close"
                trade["days"] += 1
                trade["weight"] += weight
            sides = [side for side, _, _ in current.values()]
            daily.append(Day(day, *((1 + a) * (1 + b) - 1 for a, b in zip(overnight, intraday)),
                             (1 + s_on) * (1 + s_id) - 1, weight * len(sides), weight * sum(sides), len(sides), turnover))
            held = {t: (side, target[t] * (1 + moves[t]) / (1 + intraday[2]), entry)
                    for t, (side, entry, _) in current.items()}
        last = self.calendar[-1]
        expiring = {t for t, (_, _, entry) in held.items()  # on their 21st session: sold at the final close
                    if self.prices[t].index.get(last, -HOLD_DAYS) - entry == HOLD_DAYS - 1}
        if daily:
            daily[-1] = daily[-1]._replace(turnover=daily[-1].turnover + pending
                                           + sum(abs(held[t][1]) for t in expiring))
        while daily and not daily[-1].positions and not daily[-1].raw:  # flat days after the last position
            tail = daily.pop()
            if daily:
                daily[-1] = daily[-1]._replace(turnover=daily[-1].turnover + tail.turnover)
        for t in open_trades.values():
            t["held_at_end"] = t["ticker"] not in expiring
        trades += open_trades.values()
        for t in trades:
            t.setdefault("held_at_end", False)
            t["return"] = t.pop("growth") - 1
            t["vs_universe"] = t.pop("growth_universe") - 1
            t["vs_spy"] = t.pop("growth_spy") - 1
            t["weight"] /= t["days"]
        return daily, trades

    def head_to_head(self, a, b, horizon, seed=0):
        calls = defaultdict(dict)
        for call, entry in self.calls:
            if call.model in (a, b):
                calls[call.ticker, call.day][call.model] = (call, entry)
        pairs = []
        for both in calls.values():
            # Both are scored from the later entry, when each could trade.
            if len(both) == 2 and (f := self.forward(*max(both.values(), key=lambda ce: ce[1]), horizon)):
                pairs.append((both[a][0], both[b][0], f[2]))
        if len(pairs) < MIN_PAIRS:
            return None
        by_date = defaultdict(list)
        for x, y, r in pairs:
            by_date[x.day].append((x.side - y.side) * r)
        disagree = [(x, y, r) for x, y, r in pairs if x.side != y.side]
        low, high = bootstrap(by_date, seed)
        return {"a": a, "b": b, "pairs": len(pairs), "dates": len(by_date),
                "alpha_a": fmean(x.side * r for x, _, r in pairs), "alpha_b": fmean(y.side * r for _, y, r in pairs),
                "disagreements": len(disagree), "a_right": sum((x.side - y.side) * r > 0 for x, y, r in disagree),
                "ci_low": low, "ci_high": high}

    def targets(self, model, horizon=21):
        rows = [(c, f) for c, e in self.by_model[model]
                if c.uplift is not None and abs(c.uplift) < 2 and (f := self.forward(c, e, horizon))]
        if len(rows) < MIN_CALLS:
            return None
        groups = defaultdict(list)
        for c, f in rows:
            groups[c.day].append((c.uplift, f[2]))
        correlations = [spearman(*zip(*g)) for g in groups.values() if len(g) >= MIN_DATE_CALLS]
        return {"calls": len(rows), "mean_uplift": fmean(c.uplift for c, _ in rows),
                "realized": fmean(f[0] for _, f in rows),
                "rank_correlation": fmean(correlations) if correlations else None}


def spearman(x, y):
    def ranks(values):
        order = sorted(range(len(values)), key=values.__getitem__)
        result = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                result[order[k]] = (i + j) / 2
            i = j + 1
        return result

    rx, ry = ranks(x), ranks(y)
    mx, my = fmean(rx), fmean(ry)
    numerator = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    denominator = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return numerator / denominator if denominator else 0.0


def bootstrap(by_date, seed):
    """95% interval of the mean, resampling analysis dates (calls on one date move together)."""
    rng = random.Random(seed)
    keys = sorted(by_date)
    means = sorted(fmean([v for k in rng.choices(keys, k=len(keys)) for v in by_date[k]]) for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP)]


def summarize(returns):
    """Compounded total and annualized Sharpe ratio of daily returns."""
    total = math.prod(1 + r for r in returns) - 1
    sd = pstdev(returns)
    return total, fmean(returns) / sd * math.sqrt(252) if sd else None


def bootstrap_ir(returns, seed=0):
    """95% interval of the annualized information ratio from circular block-bootstrap resamples."""
    rng, n = random.Random(seed), len(returns)
    values = []
    for _ in range(BOOTSTRAP):
        sample = [returns[(s + j) % n] for s in (rng.randrange(n) for _ in range(-(-n // BLOCK)))
                  for j in range(BLOCK)][:n]
        mean = sum(sample) / n
        sd = math.sqrt(sum((r - mean) ** 2 for r in sample) / n)
        values.append(mean / sd * math.sqrt(252) if sd else 0.0)
    values.sort()
    return values[int(0.025 * BOOTSTRAP)], values[int(0.975 * BOOTSTRAP)]


def sharpe_probability(sr, n, skew, kurtosis, benchmark=0.0):
    """Probabilistic Sharpe ratio (Bailey and López de Prado 2012): P(true per-day ratio > benchmark)."""
    spread = 1 - skew * sr + (kurtosis - 1) / 4 * sr ** 2
    return NormalDist().cdf((sr - benchmark) * math.sqrt(n - 1) / math.sqrt(spread)) if spread > 0 else None


def deflated_benchmark(daily_sharpes):
    """Expected best per-day Sharpe ratio among this many trials with no skill (Bailey and López de Prado 2014)."""
    trials, gamma = len(daily_sharpes), 0.5772156649
    normal = NormalDist()
    return math.sqrt(pvariance(daily_sharpes)) * ((1 - gamma) * normal.inv_cdf(1 - 1 / trials)
                                                  + gamma * normal.inv_cdf(1 - 1 / (trials * math.e)))


def performance(daily, trades):
    """Active (vs universe), risk, market-exposure and trading statistics of a book."""
    returns = [d.universe for d in daily]
    n = len(returns)
    total, sharpe = summarize(returns)
    mean, sd = fmean(returns), pstdev(returns)
    level = peak = 1.0
    drawdown, underwater, longest = 0.0, 0, 0
    for r in returns:
        level *= 1 + r
        peak = max(peak, level)
        drawdown = max(drawdown, 1 - level / peak)
        underwater = underwater + 1 if level < peak else 0
        longest = max(longest, underwater)
    annual = (1 + total) ** (252 / n) - 1
    downside = math.sqrt(fmean(min(r, 0.0) ** 2 for r in returns))
    skew = fmean((r - mean) ** 3 for r in returns) / sd ** 3 if sd else 0.0
    kurtosis = fmean((r - mean) ** 4 for r in returns) / sd ** 4 if sd else 3.0
    tail = sorted(returns)[: max(1, int(0.05 * n))]
    low, high = bootstrap_ir(returns)
    raw, market = [d.raw for d in daily], [d.market for d in daily]
    raw_mean, market_mean = fmean(raw), fmean(market)
    variance = pvariance(market)
    covariance = fmean(a * b for a, b in zip(raw, market)) - raw_mean * market_mean
    beta = covariance / variance if variance else 0.0
    alpha = raw_mean - beta * market_mean
    residual = sum((a - alpha - beta * b) ** 2 for a, b in zip(raw, market)) / (n - 2) if n > 2 else 0.0
    alpha_se = math.sqrt(residual * (1 / n + market_mean ** 2 / (variance * n))) if variance else 0.0
    raw_sd = pstdev(raw)
    turnover = sum(d.turnover for d in daily)
    gains = sum(t["points"] for t in trades if t["points"] > 0)
    losses = -sum(t["points"] for t in trades if t["points"] < 0)
    wins = [t["vs_universe"] for t in trades if t["vs_universe"] > 0]
    misses = [t["vs_universe"] for t in trades if t["vs_universe"] <= 0]
    daily_sharpe = mean / sd if sd else 0.0
    return {
        "vs_universe": total, "annual": annual, "volatility": sd * math.sqrt(252), "sharpe": sharpe,
        "ir_low": low, "ir_high": high, "t_stat": daily_sharpe * math.sqrt(n),
        "psr": sharpe_probability(daily_sharpe, n, skew, kurtosis),
        "daily_sharpe": daily_sharpe, "skew": skew, "kurtosis": kurtosis,
        "sortino": mean / downside * math.sqrt(252) if downside else None,
        "max_drawdown": drawdown, "drawdown_days": longest, "calmar": annual / drawdown if drawdown else None,
        "var95": -tail[-1], "cvar95": -fmean(tail), "up_days": fmean(r > 0 for r in returns),
        "unhedged": math.prod(1 + r for r in raw) - 1, "vs_spy": math.prod(1 + d.spy for d in daily) - 1,
        "beta_spy": beta, "alpha_spy": alpha * 252, "alpha_t": alpha / alpha_se if alpha_se else None,
        "correlation_spy": covariance / (raw_sd * math.sqrt(variance)) if raw_sd and variance else None,
        "trade_win_rate": fmean(t["vs_universe"] > 0 for t in trades),
        "payoff": fmean(wins) / -fmean(misses) if wins and misses and fmean(misses) else None,
        "expectancy": fmean(t["vs_universe"] for t in trades),
        "profit_factor": gains / losses if losses else None, "median_hold": median(t["days"] for t in trades),
        "positions": fmean(d.positions for d in daily), "gross": fmean(d.gross for d in daily),
        "net": fmean(d.net for d in daily),
        "long_points": sum(t["points"] for t in trades if t["side"] > 0),
        "short_points": sum(t["points"] for t in trades if t["side"] < 0),
        "turnover_year": turnover / n * 252,
        "after_costs": math.prod(1 + d.universe - COST * d.turnover for d in daily) - 1,
        "break_even_bp": sum(returns) / turnover * 1e4 if turnover else None,
    }


# ---------------------------------------------------------------- output

def pct(value, digits=1):
    return "–" if value is None else f"{value * 100:+.{digits}f}%"


def tone(value):
    return "" if not value else ("pos" if value > 0 else "neg")


def cell(value, digits=1):
    return f'<td class="num {tone(value)}">{pct(value, digits)}</td>'


def curve_svg(curves):
    """Cumulative book return vs universe, one line per model, themed for light and dark pages."""
    width, height, left, right, top, bottom = 960, 340, 56, 160, 16, 32
    first = min(c[0][0] for c in curves.values())
    last = max(c[-1][0] for c in curves.values())
    values = [v for c in curves.values() for _, v in c] + [0]
    low, high = math.floor(min(values) / 0.05) * 0.05, math.ceil(max(values) / 0.05) * 0.05
    x = lambda d: left + (d - first).days / (last - first).days * (width - left - right)
    y = lambda v: top + (high - v) / (high - low) * (height - top - bottom)
    colors = ("#d97706", "#2563eb", "#7c3aed", "#059669", "#db2777", "#6b7280")
    out = [(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
            'aria-label="Cumulative book return vs universe by model">'),
           ('<style>.g{stroke:#d2d2d7}.z{stroke:#86868b}.a{fill:#6e6e73;font:12px sans-serif}.l{font:12px sans-serif}'
            '@media (prefers-color-scheme:dark){.g{stroke:#3a3a3c}.a{fill:#a1a1a6}}</style>')]
    for k in range(round(low / 0.05), round(high / 0.05) + 1):
        v = k * 0.05
        out.append(f'<line x1="{left}" x2="{width - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="{"z" if k == 0 else "g"}"/>'
                   f'<text x="{left - 6}" y="{y(v) + 4:.1f}" class="a" text-anchor="end">{v * 100:+.0f}%</text>')
    month = date(first.year, first.month, 1)
    while month <= last:
        if month >= first:
            out.append(f'<line x1="{x(month):.1f}" x2="{x(month):.1f}" y1="{top}" y2="{height - bottom}" class="g"/>'
                       f'<text x="{x(month):.1f}" y="{height - 10}" class="a" text-anchor="middle">{month:%b}</text>')
        month = (month + timedelta(days=32)).replace(day=1)
    # End labels sit at the line's last point, pushed apart vertically where lines end close together.
    labels, placed = sorted((y(c[-1][1]), x(c[-1][0]), model) for model, c in curves.items()), {}
    for k, (label_y, label_x, model) in enumerate(labels):
        placed[model] = max([label_y, *(placed[m] + 14 for _, lx, m in labels[:k] if abs(lx - label_x) < 120)])
    for color, (model, curve) in zip(colors, curves.items()):
        points = " ".join(f"{x(d):.1f},{y(v):.1f}" for d, v in curve)
        d, v = curve[-1]
        out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2"/>'
                   f'<text x="{x(d) + 6:.1f}" y="{placed[model] + 4:.1f}" class="l" fill="{color}">{model} {v * 100:+.1f}%</text>')
    out.append("</svg>")
    return "\n".join(out)


def rating_summary(trade):
    abbreviations = {"Underweight": "UW", "Overweight": "OW", "Sell": "Sell", "Buy": "Buy"}
    counts = Counter(abbreviations[r] for _, r, _ in trade["ratings"])
    days = [d for d, _, _ in trade["ratings"]]
    span = f"{days[0]:%m-%d}" + (f"→{days[-1]:%m-%d}" if len(days) > 1 else "")
    sources = sorted({s for _, _, s in trade["ratings"]})
    by = f" by {', '.join(sources)}" if sources != [trade["model"]] else ""
    return f"{len(days)}× ({', '.join(f'{n} {k}' for k, n in counts.most_common())}) {span}{by}"


def trade_table(trades):
    rows = "".join(
        f"<tr><td>{'Long' if t['side'] > 0 else 'Short'} {t['ticker']}</td>"
        f"<td>{t['entry']:%m-%d} open → {t['exit']:%m-%d} {t['exit_at']}{' (held at end)' if t['held_at_end'] else ''}</td>"
        f"<td class='num'>{t['days']}</td>{cell(t['return'])}{cell(t['vs_universe'])}"
        f"<td class='num'>{t['weight'] * 100:.1f}%</td><td class='num {tone(t['points'])}'>{t['points'] * 100:+.2f}</td>"
        f"<td class='small'>{escape(rating_summary(t))}</td></tr>" for t in trades)
    return ("<table class='compact'><thead><tr><th>Trade</th><th>Dates (2026)</th><th>Days</th><th>Raw return</th>"
            "<th>vs universe</th><th>Avg weight</th><th>Points</th><th>Ratings behind it</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def model_section(name, trades):
    lines = [f"<h2>{name} trades</h2>",
             (f"<p>{len(trades)} trades ({sum(t['side'] > 0 for t in trades)} long, {sum(t['side'] < 0 for t in trades)} short); "
              f"about {fmean(1 / t['weight'] for t in trades):.0f} positions open on average, "
              f"{fmean(t['weight'] for t in trades):.1%} each; median hold {median(t['days'] for t in trades):.0f} trading days. "
              f"Average trade {pct(fmean(t['return'] for t in trades), 2)} raw, {pct(fmean(t['vs_universe'] for t in trades), 2)} "
              f"vs universe; {fmean(t['return'] > 0 for t in trades):.0%} made money, "
              f"{fmean(t['vs_universe'] > 0 for t in trades):.0%} beat the universe.</p>"),
             ("<table><thead><tr><th>Side</th><th class='num'>Trades</th><th class='num'>Beat universe</th>"
              "<th class='num'>Avg raw return</th><th class='num'>Avg vs universe</th><th class='num'>Points</th></tr></thead><tbody>")]
    for side, label in ((1, "Long"), (-1, "Short")):
        group = [t for t in trades if t["side"] == side]
        if group:
            points = sum(t["points"] for t in group)
            lines.append(f"<tr><td>{label}</td><td class='num'>{len(group)}</td>"
                         f"<td class='num'>{fmean(t['vs_universe'] > 0 for t in group):.0%}</td>"
                         f"{cell(fmean(t['return'] for t in group), 2)}{cell(fmean(t['vs_universe'] for t in group), 2)}"
                         f"<td class='num {tone(points)}'>{points * 100:+.2f}</td></tr>")
    lines.append("</tbody></table>")
    ranked = sorted(trades, key=lambda t: -t["points"])
    lines += ["<h3>Best trades</h3>", trade_table(ranked[:8]), "<h3>Worst trades</h3>", trade_table(ranked[::-1][:8])]
    by_ticker = defaultdict(list)
    for t in trades:
        by_ticker[t["ticker"]].append(t)
    rows = []
    for ticker, group in sorted(by_ticker.items(), key=lambda kv: -sum(t["points"] for t in kv[1])):
        longs = sum(t["side"] > 0 for t in group)
        points = sum(t["points"] for t in group)
        rows.append(f"<tr><td>{ticker}</td><td class='num'>{longs}</td><td class='num'>{len(group) - longs}</td>"
                    f"<td class='num'>{sum(t['days'] for t in group)}</td>{cell(math.prod(1 + t['return'] for t in group) - 1, 0)}"
                    f"<td class='num {tone(points)}'>{points * 100:+.2f}</td></tr>")
    lines.append(f"<details><summary>Every ticker ({len(by_ticker)})</summary><table class='compact'><thead><tr>"
                 "<th>Ticker</th><th class='num'>Long trades</th><th class='num'>Short trades</th><th class='num'>Days held</th>"
                 f"<th class='num'>Raw P&amp;L</th><th class='num'>Points</th></tr></thead><tbody>{''.join(rows)}</tbody></table></details>")
    lines.append(f"<details><summary>Every trade ({len(trades)})</summary>"
                 f"{trade_table(sorted(trades, key=lambda t: (t['entry'], t['ticker'])))}</details>")
    return "\n".join(lines)


CSS = """
:root{--fg:#1d1d1f;--muted:#6e6e73;--bg:#fff;--surface:#f5f5f7;--border:#d2d2d7;--pos:#1a7f37;--neg:#c62828}
@media (prefers-color-scheme:dark){:root{--fg:#f5f5f7;--muted:#a1a1a6;--bg:#111113;--surface:#1c1c1f;--border:#3a3a3c;--pos:#4ade80;--neg:#f87171}}
body{font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--fg);background:var(--bg);max-width:1100px;margin:0 auto;padding:32px 24px 80px}
a{color:inherit}h1{font-size:28px;margin:0 0 4px}h2{margin-top:44px;border-bottom:1px solid var(--border);padding-bottom:6px}h3{margin-top:24px}
.small,.sub{color:var(--muted)}.small{font-size:13px}
table{border-collapse:collapse;width:100%;margin:10px 0 18px;font-size:14px}th,td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
th{background:var(--surface);font-weight:600}td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.compact{font-size:12.5px}table.compact td{padding:4px 6px}.pos{color:var(--pos)}.neg{color:var(--neg)}
details{margin:10px 0}summary{cursor:pointer;font-weight:600}svg{width:100%;height:auto}.scroll{overflow-x:auto}
"""


def html_table(header, numeric, rows):
    def cell_html(text, number):
        text = re.sub(r"`([^`]*)`", r"<code>\1</code>", escape(str(text)))
        return f"<td class='num'>{text}</td>" if number else f"<td>{text}</td>"
    head = "".join(f"<th class='num'>{escape(h)}</th>" if n else f"<th>{escape(h)}</th>" for h, n in zip(header, numeric))
    body = "".join("<tr>" + "".join(cell_html(c, n) for c, n in zip(row, numeric)) + "</tr>" for row in rows)
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def report_html(page: Path, curves, details, meta):
    families, models = read_rows(page, "families.csv"), read_rows(page, "models.csv")
    sections = [(title, html_table(*render(families, "Family")), html_table(*render(models, "Model")))
                for title, render in TABLE_SECTIONS]
    family_html = "".join(f"<h3>{title}</h3>{table}" for title, table, _ in sections)
    model_html = "".join(f"<h3>{title}</h3>{table}" for title, _, table in sections)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TradingAgents model backtest: full report</title><style>{CSS}</style></head><body>
<p class="small"><a href="index.html">← Study</a></p>
<h1>TradingAgents model backtest: full report</h1>
<p class="sub">{meta['decisions']:,} decisions from <a href="https://altairworld.com/TradingAgents/">altairworld.com/TradingAgents</a>,
{meta['first_date']} to {meta['last_date']}; prices through {meta['price_end']}. Capped books hold at most {CAP:.0%} of capital
in one position. Execution rules and the meaning of every column are in the <a href="index.html">study</a>.</p>
<h2>Model families: cumulative capped book vs universe</h2>{curves['families']}
<h2>Results by model family</h2>{html_table(*books_table(families, "Family"))}
{family_html}
<h3>Monthly active return</h3>{html_table(*monthly_table(read_rows(page, "family_monthly.csv")))}
<h3>Models behind each family</h3>{html_table(*lineup_markdown(read_rows(page, "family_models.csv")))}
<h3>Family head-to-head on the same calls</h3>{html_table(*matches_markdown(read_rows(page, "family_head_to_head.csv"), "Family", 1))}
<h2>Models: cumulative capped book vs universe</h2>{curves['models']}
<h2>Results by model</h2>{html_table(*books_table(models, "Model"))}
{model_html}
<h3>Model head-to-head on the same calls</h3>{html_table(*matches_markdown(read_rows(page, "head_to_head.csv"), "Model", 2))}
<h2>Price targets</h2>{html_table(*targets_markdown(read_rows(page, "targets.csv")))}
{details}
<p class="small"><b>Disclaimer:</b> AI-generated research tested for information only. Not financial or investment advice.</p>
</body></html>
"""


def evaluate(study):
    """Per-call statistics and both books for every name with enough calls, best capped book first."""
    rows, trades_by_name, dailies = [], {}, {}
    for name in study.by_model:
        stats = {h: study.per_call(name, h) for h in HORIZONS}
        if not stats[10]:
            continue
        equal, _ = study.book(name)
        capped, trades = study.book(name, CAP)
        late, _ = study.book(name, CAP, delay=1)
        points = sum(t["points"] for t in trades)
        top = max(trades, key=lambda t: t["points"])
        row = {"model": name, "book_start": capped[0].day, "book_end": capped[-1].day, "book_days": len(capped)}
        row |= {f"capped_{key}": value for key, value in performance(capped, trades).items()}
        row["capped_late"] = summarize([d.universe for d in late])[0] if late else None
        row["equal_vs_universe"], row["equal_sharpe"] = summarize([d.universe for d in equal])
        row |= {"trades": len(trades), "long_trades": sum(t["side"] > 0 for t in trades),
                "top_trade": f"{'Long' if top['side'] > 0 else 'Short'} {top['ticker']}",
                "top_trade_points": top["points"], "top_trade_share": top["points"] / points if points > 0 else 0.0}
        for h, s in stats.items():
            for key, value in (s or {}).items():
                row[f"{key}_{h}d"] = value
        row.setdefault("alpha_universe_21d", None)
        row.setdefault("rank_correlation_21d", None)
        rows.append(row)
        trades_by_name[name] = trades
        dailies[name] = capped
    rows.sort(key=lambda m: -m["capped_vs_universe"])
    shared = Counter()
    for group in _groups(study).values():
        names = sorted(group)
        shared.update((a, b) for i, a in enumerate(names) for b in names[i + 1:])
    matches = [h for (a, b), _ in shared.most_common() if (h := study.head_to_head(a, b, 21))]
    return rows, matches, trades_by_name, dailies


def cumulative(daily):
    running, curve = 1.0, []
    for d in daily:
        running *= 1 + d.universe
        curve.append((d.day, running - 1))
    return curve


def run(decisions: Path, cache: Path, output: Path, end: date):
    raw = list(csv.DictReader(decisions.open(newline="", encoding="utf-8")))
    calls = load_calls(decisions)
    start = min(c.day for c in calls) - timedelta(days=14)
    prices = load_prices({c.ticker for c in calls} | {BENCHMARK}, cache / end.isoformat(), start, end)
    study = Study(calls, prices)
    models, matches, model_trades, model_dailies = evaluate(study)
    targets = [dict(model=m["model"], **t) for m in sorted(models, key=lambda m: m["model"])
               if (t := study.targets(m["model"]))]
    family_calls, replaced = frontier_calls(calls)
    families_study = Study(family_calls, prices)
    families, family_matches, family_trades, family_dailies = evaluate(families_study)
    # Compare the families still publishing over the days all of their books were open.
    current = [f for f in families if f["book_end"] == study.calendar[-1]]
    window_start = max(f["book_start"] for f in current)
    for f in families:
        window = [d.universe for d in family_dailies[f["model"]] if d.day >= window_start] if f in current else []
        f["window_start"] = window_start if window else None
        f["window_vs_universe"], f["window_sharpe"] = summarize(window) if window else (None, None)
    # Deflate each book's information ratio for the number of books tested here.
    tested = families + models
    hurdle = deflated_benchmark([row["capped_daily_sharpe"] for row in tested])
    for row in tested:
        row["capped_dsr"] = sharpe_probability(row["capped_daily_sharpe"], row["book_days"], row["capped_skew"],
                                               row["capped_kurtosis"], hurdle)
    months = sorted({f"{d.day:%Y-%m}" for f in families for d in family_dailies[f["model"]]})
    monthly = []
    for f in families:
        by_month = defaultdict(list)
        for d in family_dailies[f["model"]]:
            by_month[f"{d.day:%Y-%m}"].append(d.universe)
        monthly.append({"model": f["model"], **{m: (math.prod(1 + r for r in by_month[m]) - 1 if m in by_month else None)
                                                 for m in months}})
    lineup = []
    for name in sorted(families_study.by_model):
        used = defaultdict(list)
        for call, _ in families_study.by_model[name]:
            used[call.source].append(call.day)
        lineup += [{"family": name, "model": m, "first": min(d), "last": max(d), "calls": len(d)}
                   for m, d in sorted(used.items(), key=lambda kv: min(kv[1]))]

    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "models.csv", models)
    write_csv(output / "families.csv", families)
    write_csv(output / "family_models.csv", lineup)
    write_csv(output / "head_to_head.csv", matches)
    write_csv(output / "family_head_to_head.csv", family_matches)
    write_csv(output / "targets.csv", targets)
    write_csv(output / "family_monthly.csv", monthly)
    write_csv(output / "trades.csv", [
        {"level": level, **{k: t[k] for k in ("model", "ticker", "entry", "exit", "exit_at", "days", "return",
                                              "vs_universe", "vs_spy", "weight", "points", "held_at_end")},
         "side": "long" if t["side"] > 0 else "short",
         "ratings": " ".join(f"{d}:{r}:{s}" for d, r, s in t["ratings"])}
        for level, groups in (("family", family_trades), ("model", model_trades))
        for name in sorted(groups) for t in sorted(groups[name], key=lambda t: (t["entry"], t["ticker"]))])
    shown = [m["model"] for m in sorted(models, key=lambda m: -m["calls_10d"])[:6]]
    curves = {"models": curve_svg({m: cumulative(model_dailies[m]) for m in shown}),
              "families": curve_svg({f["model"]: cumulative(family_dailies[f["model"]]) for f in families})}
    (output / "curve.svg").write_text(curves["models"] + "\n", encoding="utf-8")
    (output / "families.svg").write_text(curves["families"] + "\n", encoding="utf-8")
    meta = {"rows": len(raw), "decisions": len(study.calls), "tickers": len(study.universe),
            "models": len(study.by_model), "first_date": str(min(c.day for c, _ in study.calls)),
            "last_date": str(max(c.day for c, _ in study.calls)), "price_end": str(study.calendar[-1])}
    details = "\n".join([*(model_section(f"{family_label(f['model'])} family", family_trades[f["model"]]) for f in families),
                         *(model_section(m["model"], model_trades[m["model"]]) for m in models[:DETAILS])])
    (output / "report.html").write_text(report_html(output, curves, details, meta), encoding="utf-8")
    spy = study.spy
    (output / "summary.json").write_text(json.dumps(
        {**meta, "cap": CAP, "frontier_replaced_calls": replaced, "family_window_start": str(window_start),
         "spy_since_window": spy.close[-1] / spy.open[spy.index[window_start]] - 1,
         "universe_since_window": study.window(window_start, study.calendar[-1]),
         "underweight_share": fmean(c.rating in ("Underweight", "Sell") for c, _ in study.calls)}, indent=1) + "\n",
        encoding="utf-8")
    if output.resolve() == PAGE:
        sync_article(ARTICLE, PAGE)
    for level, rows in (("family", families), ("model", models)):
        for m in rows:
            print(f"{level:6} {m['model']:22} capped {pct(m['capped_vs_universe'])} (sharpe {m['capped_sharpe']:.1f})  "
                  f"equal {pct(m['equal_vs_universe'])}  21d alpha {pct(m['alpha_universe_21d'], 2)}  "
                  f"window {pct(m.get('window_vs_universe'))}  top {m['top_trade']} {m['top_trade_share']:.0%}")
    print(json.dumps(meta), "replaced", replaced, "window from", window_start)


def _groups(study):
    groups = defaultdict(set)
    for call, _ in study.calls:
        groups[call.ticker, call.day].add(call.model)
    return groups


def family_label(name):
    return name.upper() if len(name) <= 3 else name.title()


# ---------------------------------------------------------------- article tables

def text_number(value, digits):
    text = f"{float(value):.{digits}f}"
    return (text.lstrip("-") if float(text) == 0 else text).replace("-", "−")


def text_pct(value, digits=1):
    return "–" if value in ("", None) else text_number(float(value) * 100, digits) + "%"


def text_day(value):
    day = date.fromisoformat(value)
    return f"{day:%b} {day.day}"


def markdown_table(header, numeric, rows):
    return ["| " + " | ".join(header) + " |", "|" + "|".join("---:" if n else "---" for n in numeric) + "|",
            *("| " + " | ".join(str(c) for c in row) + " |" for row in rows)]


def text_ratio(value, digits=2):
    return "–" if value in ("", None) else text_number(value, digits)


def books_table(rows, label):
    window = next((r["window_start"] for r in rows if r.get("window_start")), None)
    header = [label, "Book days", "Active return", "Information ratio", *([f"Since {text_day(window)}"] if window else []),
              "Equal weight", "Per-call 21d alpha", "Trades", "Biggest trade's share"]
    body = []
    for r in rows:
        share = float(r["top_trade_share"])
        body.append([f"`{r['model']}`", f"{text_day(r['book_start'])} – {text_day(r['book_end'])}",
                     text_pct(r["capped_vs_universe"]), text_ratio(r["capped_sharpe"], 1),
                     *([text_pct(r["window_vs_universe"])] if window else []), text_pct(r["equal_vs_universe"]),
                     text_pct(r["alpha_universe_21d"], 2), r["trades"],
                     "—" if share <= 0 else "over 100%" if share > 1 else f"{share:.0%}"])
    return header, [False, False, *[True] * (len(header) - 2)], body


def numeric(header):
    return [False, *[True] * (len(header) - 1)]


def active_table(rows, label):
    header = [label, "Days", "Active return", "Annualized", "Tracking error", "Information ratio", "95% interval",
              "t-stat", "P(IR > 0)", "Deflated P(IR > 0)"]
    return header, numeric(header), [
        [f"`{r['model']}`", r["book_days"], text_pct(r["capped_vs_universe"]), text_pct(r["capped_annual"], 0),
         text_pct(r["capped_volatility"], 1), text_ratio(r["capped_sharpe"], 1),
         f"{text_ratio(r['capped_ir_low'], 1)} to {text_ratio(r['capped_ir_high'], 1)}", text_ratio(r["capped_t_stat"], 1),
         text_pct(r["capped_psr"], 0), text_pct(r["capped_dsr"], 1)] for r in rows]


def risk_table(rows, label):
    header = [label, "Max drawdown", "Longest drawdown (days)", "Calmar", "Sortino", "Daily VaR 95%",
              "Daily CVaR 95%", "Skew", "Excess kurtosis", "Up days"]
    return header, numeric(header), [
        [f"`{r['model']}`", text_pct(r["capped_max_drawdown"]), r["capped_drawdown_days"], text_ratio(r["capped_calmar"], 1),
         text_ratio(r["capped_sortino"], 1), text_pct(r["capped_var95"], 2), text_pct(r["capped_cvar95"], 2),
         text_ratio(r["capped_skew"]), text_ratio(float(r["capped_kurtosis"]) - 3), text_pct(r["capped_up_days"], 0)]
        for r in rows]


def exposure_table(rows, label):
    header = [label, "Unhedged return", "Beta to SPY", "Alpha vs SPY a year", "Alpha t-stat", "Correlation to SPY",
              "Gross exposure", "Net exposure"]
    return header, numeric(header), [
        [f"`{r['model']}`", text_pct(r["capped_unhedged"]), text_ratio(r["capped_beta_spy"]),
         text_pct(r["capped_alpha_spy"], 0), text_ratio(r["capped_alpha_t"], 1), text_ratio(r["capped_correlation_spy"]),
         text_pct(r["capped_gross"], 0), text_pct(r["capped_net"], 0)] for r in rows]


def trading_table(rows, label):
    header = [label, "Trades", "Hit rate", "Payoff ratio", "Expectancy per trade", "Profit factor", "Long points",
              "Short points", "Median hold (days)", "Turnover / year", "After 10 bp a side", "Break-even cost",
              "A day late"]
    return header, numeric(header), [
        [f"`{r['model']}`", r["trades"], text_pct(r["capped_trade_win_rate"], 0), text_ratio(r["capped_payoff"]),
         text_pct(r["capped_expectancy"], 2), text_ratio(r["capped_profit_factor"]),
         text_number(float(r["capped_long_points"]) * 100, 1), text_number(float(r["capped_short_points"]) * 100, 1),
         text_number(r["capped_median_hold"], 0), text_number(r["capped_turnover_year"], 0) + "×",
         text_pct(r["capped_after_costs"]),
         "–" if not r["capped_break_even_bp"] else text_number(r["capped_break_even_bp"], 0) + " bp",
         text_pct(r["capped_late"])] for r in rows]


def signal_table(rows, label):
    header = [label, "Calls", "Dates", "Per-call 21d alpha", "95% interval", "Hit rate", "Mean IC", "IC IR",
              "IC t-stat", "Dates with IC > 0"]
    body = []
    for r in rows:
        low, high = r["ci_low_21d"], r["ci_high_21d"]
        interval = "–" if not low else "one date" if low == high else f"{text_pct(low, 2)} to {text_pct(high, 2)}"
        body.append([f"`{r['model']}`", r["calls_21d"] or "–", r["dates_21d"] or "–", text_pct(r["alpha_universe_21d"], 2),
                     interval, text_pct(r["hit_rate_21d"], 0), text_ratio(r["rank_correlation_21d"]),
                     text_ratio(r["ic_ir_21d"]), text_ratio(r["ic_t_21d"], 1), text_pct(r["ic_positive_21d"], 0)])
    return header, numeric(header), body


def monthly_table(rows):
    months = [k for k in rows[0] if k != "model"]
    header = ["Family", *(f"{date.fromisoformat(m + '-01'):%b %Y}" for m in months)]
    return header, numeric(header), [[f"`{r['model']}`", *(text_pct(r[m]) for m in months)] for r in rows]


def matches_markdown(rows, label, min_dates):
    body = [[f"`{r['a']}`", f"`{r['b']}`", r["pairs"], r["dates"], text_pct(r["alpha_a"], 2), text_pct(r["alpha_b"], 2),
             f"{r['a_right']} of {r['disagreements']}",
             "one date" if r["ci_low"] == r["ci_high"] else f"{text_pct(r['ci_low'], 2)} to {text_pct(r['ci_high'], 2)}"]
            for r in rows if int(r["dates"]) >= min_dates][:8]
    return ([f"{label} A", f"{label} B", "Shared calls", "Dates", "A alpha", "B alpha",
             "A right when they disagreed", "95% interval of A − B"], [False, False, *[True] * 6], body)


def lineup_markdown(rows):
    return (["Family", "Model", "Calls used", "Calls"], [False, False, False, True],
            [[f"`{r['family']}`", f"`{r['model']}`", f"{text_day(r['first'])} – {text_day(r['last'])}", r["calls"]]
             for r in rows])


def targets_markdown(rows):
    return (["Model", "Calls", "Mean target uplift", "Realized 21d return", "Uplift rank correlation"],
            [False, True, True, True, True],
            [[f"`{r['model']}`", r["calls"], text_pct(r["mean_uplift"]), text_pct(r["realized"]),
              text_ratio(r["rank_correlation"])] for r in rows])


# Detailed metric tables, in report order; the article shows all of them for families and the first for models.
TABLE_SECTIONS = [("Active return", active_table), ("Risk", risk_table), ("Market exposure", exposure_table),
                  ("Trading", trading_table), ("Signal quality", signal_table)]

ARTICLE_TABLES = {  # result file -> the tables that follow, in order, each paragraph linking it
    "families.csv": [lambda rows: books_table(rows, "Family"),
                     *((lambda rows, render=render: render(rows, "Family")) for _, render in TABLE_SECTIONS)],
    "family_monthly.csv": [monthly_table],
    "family_models.csv": [lineup_markdown],
    "family_head_to_head.csv": [lambda rows: matches_markdown(rows, "Family", 1)],
    "models.csv": [lambda rows: books_table(rows, "Model"), lambda rows: active_table(rows, "Model")],
    "head_to_head.csv": [lambda rows: matches_markdown(rows, "Model", 2)],
    "targets.csv": [targets_markdown],
}


def read_rows(page: Path, name):
    with (page / name).open(newline="", encoding="utf-8") as file:
        return list(csv.DictReader(file))


def sync_article(article: Path, page: Path, check=False):
    """Regenerate the article's result tables from the page's CSVs; with `check`, return whether any is stale."""
    lines = article.read_text(encoding="utf-8").splitlines()
    out, used, i = [], Counter(), 0
    while i < len(lines):
        out.append(lines[i])
        i += 1
        name = next((n for n in ARTICLE_TABLES if f"/{page.name}/{n})" in out[-1]), None)
        if name is None:
            continue
        while i < len(lines) and not lines[i].strip():
            out.append(lines[i])
            i += 1
        if used[name] == len(ARTICLE_TABLES[name]) or i == len(lines) or not lines[i].startswith("|"):
            raise ValueError(f"{article}: link {name} in the paragraph right above each of its "
                             f"{len(ARTICLE_TABLES[name])} tables, and nowhere else")
        while i < len(lines) and lines[i].startswith("|"):
            i += 1
        out += markdown_table(*ARTICLE_TABLES[name][used[name]](read_rows(page, name)))
        used[name] += 1
    if missing := [n for n, tables in ARTICLE_TABLES.items() if used[n] < len(tables)]:
        raise ValueError(f"{article}: too few paragraphs link {', '.join(missing)}")
    text = "\n".join(out) + "\n"
    stale = text != article.read_text(encoding="utf-8")
    if not check:
        article.write_text(text, encoding="utf-8")
    return stale


def headlines(page: Path):
    rows = {}
    for name in ("families.csv", "models.csv"):
        if (page / name).exists():
            with (page / name).open(newline="", encoding="utf-8") as file:
                rows |= {r["model"]: r for r in csv.DictReader(file)}
    return rows


def refresh(end: date, workers: int):
    before = headlines(PAGE)
    fetch(HERE / "decisions.csv", workers)
    run(HERE / "decisions.csv", PRICES, PAGE, end)
    subprocess.run(["uv", "run", "scripts/build_spike_pages.py"], cwd=ROOT, check=True)
    print("\nWhat moved (capped book vs universe, per-call 21d alpha); update the article's prose to match:")
    for name, new in headlines(PAGE).items():
        old = before.get(name, {})
        print(f"  {name:24} book {text_pct(old.get('capped_vs_universe'))} -> {text_pct(new['capped_vs_universe'])}"
              f"  alpha {text_pct(old.get('alpha_universe_21d'), 2)} -> {text_pct(new['alpha_universe_21d'], 2)}"
              f"  days {old.get('book_days', '–')} -> {new['book_days']}")


def write_csv(path: Path, rows):
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in row.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("refresh", help="fetch new decisions, rerun, rebuild the page and print what moved")
    p.add_argument("--end", type=date.fromisoformat, default=date.today() - timedelta(days=1),
                   help="last price date (default: yesterday)")
    p.add_argument("--workers", type=int, default=8)
    f = commands.add_parser("fetch", help="download every published decision")
    f.add_argument("--output", type=Path, default=HERE / "decisions.csv")
    f.add_argument("--workers", type=int, default=8)
    r = commands.add_parser("run", help="backtest the frozen decisions")
    r.add_argument("--decisions", type=Path, default=HERE / "decisions.csv")
    r.add_argument("--prices", type=Path, default=PRICES, help="folder of daily-bar caches, one per end date")
    r.add_argument("--output", type=Path, default=PAGE)
    r.add_argument("--end", type=date.fromisoformat,
                   help="last price date (default: the published page's, to reproduce it)")
    commands.add_parser("check", help="fail if the article's tables differ from the page's result files")
    args = parser.parse_args()
    if args.command == "refresh":
        refresh(args.end, args.workers)
    elif args.command == "fetch":
        fetch(args.output, args.workers)
    elif args.command == "run":
        end = args.end or date.fromisoformat(json.loads((PAGE / "summary.json").read_text())["price_end"])
        run(args.decisions, args.prices, args.output, end)
    elif sync_article(ARTICLE, PAGE, check=True):
        sys.exit(f"Stale tables in {ARTICLE.relative_to(ROOT)}; run: python3 -m experiments.altair_tradingagents.study run")


if __name__ == "__main__":
    main()
