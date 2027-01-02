"""Step 1, forecast: read the published forecasts and state each one as something that can be traded.

The TradingAgents index lists every forecast in daily tables: ticker, model, rating, price, target, confidence
and horizon. Some rows lack what their report states, so `complete` reads those reports. `clean` checks them against prices known when they were written. Days are ordinals of `date`.
"""

import bisect
import calendar
import html
import json
import math
import re
import urllib.request
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

from experiments.altair_tradingagents.study import ALIASES, MAX_LAG, known_after

INDEX = "https://tradingagents-reports-cep.pages.dev/TradingAgents/"

DECISIONS = Path(__file__).with_name("report_decisions.json")  # of reports the index lists incompletely
COLUMNS = ["Ticker", "Model", "Suggestion", "Current", "Target", "Target uplift", "1Y uplift", "Confidence", "Horizon"]
RATINGS = ("Buy", "Overweight", "Hold", "Underweight", "Sell")
CONFIDENCES = ("High", "Medium", "Low")
REPORT = re.compile(r"(?:^|/)(?P<ticker>[A-Z0-9][A-Z0-9.^-]{0,31})/(?P<run>(?P<day>\d{8})_[A-Za-z0-9][A-Za-z0-9._-]*_"
                    r"(?P<made>\d{8})_(?P<time>\d{6}))/complete_report/$")

# The report's price must be this close to a close in the sessions up to its analysis date. Some reports quote an
# index level or a per-share figure as the price.
PRICE_TOLERANCE = 0.05
PRICE_SESSIONS = 5
MAX_TARGET_RATIO = 3  # a target this many times the price, or less, is another figure misread as one
SIDES = {"Buy": 1, "Overweight": 1, "Hold": 0, "Underweight": -1, "Sell": -1}

# A report ends with the portfolio manager's decision, one field per paragraph.
DECISION = re.compile(r"<p><strong>(Rating|Price Target|Time Horizon)</strong>:\s*(.*?)</p>", re.DOTALL)

DURATION = re.compile(r"(\d+)(?:\s*[-–—]\s*(\d+))?\+?[\s-]*(?:full\s+)?(trading|calendar)?\s*"
                      r"(sessions?|days?|d|weeks?|w|months?|m|quarters?|years?)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Forecast:
    ticker: str
    model: str
    url: str  # relative to the index
    day: int
    made: int
    made_at: str  # HHMMSS
    rating: str | None
    price: float | None
    target: float | None
    confidence: str | None
    horizon_text: str
    horizon: tuple[str, int] | None  # ("sessions" | "days" | "months", count)


@dataclass(frozen=True, slots=True)
class Closes:
    """Split-adjusted closes, and the splits behind them as (day, new shares per old)."""
    days: list[int]
    closes: list[float]
    splits: list[tuple[int, float]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Tradable:
    """A forecast in today's share units. Only `side`, `expected` and `horizon` decide how it trades."""
    forecast: Forecast
    after: int  # it can trade from the first open after this day
    side: int  # 1 long, -1 short, 0 flat
    price: float | None
    target: float | None
    problem: str | None  # why it cannot be traded, if it cannot

    @property
    def expected(self):
        """Expected log return to the target."""
        return math.log(self.target / self.price) if self.price and self.target else None


# ---------------------------------------------------------------- the index

class _Tables(HTMLParser):
    """Every table as its header texts and rows of (first link, cell texts)."""

    def __init__(self):
        super().__init__()
        self.tables, self._cell, self._link = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append(([], []))
        elif tag == "tr" and self.tables:
            self._link = None
            self.tables[-1][1].append([None, []])
        elif tag in ("td", "th") and self.tables:
            self._cell = []
        elif tag == "a" and self._cell is not None and self._link is None:
            self._link = self.tables[-1][1][-1][0] = dict(attrs).get("href")

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            text = " ".join("".join(self._cell).split())
            (self.tables[-1][0] if tag == "th" else self.tables[-1][1][-1][1]).append(text)
            self._cell = None


def _money(text):
    value = float(text[1:].replace(",", "")) if re.fullmatch(r"\$[\d,]+(?:\.\d+)?", text) else 0
    return value if value > 0 else None


def parse_horizon(text):
    """The longest duration a horizon states, at the far end of its range; None when it names only an event.

    "4-6w" is six weeks, and "6w tactical; 12m for the price target" twelve months.
    """
    longest, length = None, 0
    for low, high, kind, unit in DURATION.findall(text):
        count, letter = int(high or low), unit[0].lower()
        if letter in "sd":
            horizon = ("sessions" if letter == "s" or kind.lower() == "trading" else "days", count)
        elif letter == "w":
            horizon = ("days", count * 7)
        else:
            horizon = ("months", count * {"m": 1, "q": 3, "y": 12}[letter])
        days = horizon[1] * {"sessions": 1.4, "days": 1, "months": 30.4}[horizon[0]]  # only to compare units
        if days > length:
            longest, length = horizon, days
    return longest


def parse_index(page):
    """One forecast per ticker, model and analysis date. Fails if the tables' columns change."""
    def ordinal(digits):
        return date.fromisoformat(f"{digits[:4]}-{digits[4:6]}-{digits[6:]}").toordinal()

    parser, forecasts = _Tables(), {}
    parser.feed(page)
    for header, rows in parser.tables:
        if header != COLUMNS:
            continue
        for href, cells in rows:
            match = REPORT.search(href or "")
            if not match or len(cells) != len(COLUMNS):
                continue
            _, model, suggestion, current, target, _, _, confidence, horizon = cells
            # "Action / Rating": the portfolio rating decides; the trader's action stands in when there is none.
            action, _, rating = (part.strip() for part in suggestion.partition("/"))
            url = f"{match['ticker']}/{match['run']}/complete_report/"
            forecasts[url] = Forecast(
                match["ticker"], model, url, ordinal(match["day"]), ordinal(match["made"]), match["time"],
                next((r for r in (rating, action) if r in RATINGS), None), _money(current), _money(target),
                confidence if confidence in CONFIDENCES else None, horizon, parse_horizon(horizon))
    if not forecasts:
        raise ValueError("the index lists no forecasts")
    return list(forecasts.values())


def end_day(day, horizon):
    """The last day of a horizon in days or months. A month-end start stays inside the target month."""
    unit, count = horizon
    if unit == "days":
        return day + count
    start = date.fromordinal(day)
    year, month = divmod(start.year * 12 + start.month - 1 + count, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])).toordinal()


def last_session(days, day, horizon):
    """Index of the last session of a horizon; past the end of `days` while it is still running."""
    if horizon[0] == "sessions":
        return bisect.bisect_right(days, day) - 1 + horizon[1]
    end = end_day(day, horizon)
    return len(days) if end > days[-1] else bisect.bisect_right(days, end) - 1


# ---------------------------------------------------------------- cleaning

def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "quant-research-forecast-evaluation/2.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def parse_decision(page):
    """Rating, target and horizon text of a report's final decision; None for what it does not state."""
    _, found, text = page.rpartition('id="portfolio-manager"')
    stated = {name: " ".join(html.unescape(value).split()) for name, value in DECISION.findall(text)} if found else {}
    target = re.match(r"\$?([\d,]*\d(?:\.\d+)?)(?![\d.]*%)", stated.get("Price Target", ""))
    rating = stated.get("Rating", "").title()
    return [rating if rating in RATINGS else None, float(target[1].replace(",", "")) if target else None, stated.get("Time Horizon")]


def complete(forecasts, decision):
    """Fill what the index leaves out from `decision(url)`. The index repeats the price as the target of such rows."""
    result = []
    for f in forecasts:
        if f.rating and f.target and f.horizon:
            result.append(f)
            continue
        rating, target, horizon = decision(f.url)
        text = horizon if not f.horizon and horizon else f.horizon_text
        result.append(replace(f, rating=f.rating or rating, target=target if target or not f.rating else f.target,
                              horizon_text=text, horizon=f.horizon or parse_horizon(text)))
    return result


def read(url=INDEX):
    """Every published forecast, with one name per model. Reports in `DECISIONS` are not downloaded again."""
    saved = json.loads(DECISIONS.read_text(encoding="utf-8"))

    def decision(path):
        if path not in saved:
            saved[path] = parse_decision(_get(url + path))
        return saved[path]

    return [replace(f, model=ALIASES.get(f.model, f.model)) for f in complete(parse_index(_get(url)), decision)]


def clean(forecasts, closes):
    """Each forecast as a `Tradable`, in order of when it became public.

    `closes` holds split-adjusted closes by ticker. Prices in reports are not split-adjusted, so later splits only
    convert their units.
    """
    result = []
    for f in forecasts:
        day = date.fromordinal(f.day)
        made = datetime.strptime(f"{date.fromordinal(f.made):%Y%m%d}{f.made_at}", "%Y%m%d%H%M%S")
        after = (known_after(day, made) or day).toordinal()
        stock = closes.get(f.ticker)
        base = bisect.bisect_right(stock.days, f.day) - 1 if stock else -1
        factor = math.prod(ratio for when, ratio in stock.splits if when > f.day) if stock else 1
        price = f.price / factor if f.price else None
        recent = stock.closes[max(0, base - PRICE_SESSIONS + 1): base + 1] if base >= 0 else []
        if f.price is None and recent:
            price = recent[-1]  # no price stated: the last close it could have seen
        elif price and not any(abs(price / close - 1) <= PRICE_TOLERANCE for close in recent):
            price = None
        target = f.target / factor if price and f.target else None
        if target and abs(math.log(target / price)) >= math.log(MAX_TARGET_RATIO):
            target = None
        side = SIDES.get(f.rating, 0)
        problem = ("written late" if f.made - f.day > MAX_LAG.days else "no market price" if not recent
                   else "no rating" if f.rating is None else "no stated length of time" if f.horizon is None
                   else "price misread" if price is None else None if not side
                   else "target missing or misread" if target is None
                   else "target against the rating" if side * (target - price) <= 0 else None)
        result.append(Tradable(f, after, side, price, target, problem))
    return sorted(result, key=lambda t: (t.after, t.forecast.day, t.forecast.ticker, t.forecast.model))


def save_decisions(url=INDEX):
    """Save the decisions of all reports the index lists incompletely."""
    saved = {}
    complete(parse_index(_get(url)), lambda path: saved.setdefault(path, parse_decision(_get(url + path))))
    DECISIONS.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(saved.items())) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    save_decisions()
