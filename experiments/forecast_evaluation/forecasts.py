"""Published forecasts, and what the price did by the end of each one's horizon.

The TradingAgents index lists every forecast in daily tables: ticker, model, rating, price, target, confidence
and horizon. A forecast is settled only once every horizon it stated has passed. Days are ordinals of `date`.
"""

import bisect
import calendar
import math
import re
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser

COLUMNS = ["Ticker", "Model", "Suggestion", "Current", "Target", "Target uplift", "1Y uplift", "Confidence", "Horizon"]
RATINGS = ("Buy", "Overweight", "Hold", "Underweight", "Sell")
CONFIDENCES = ("High", "Medium", "Low")
REPORT = re.compile(r"(?:^|/)(?P<ticker>[A-Z0-9][A-Z0-9.^-]{0,31})/(?P<run>(?P<day>\d{8})_[A-Za-z0-9][A-Za-z0-9._-]*_"
                    r"(?P<made>\d{8})_(?P<time>\d{6}))/complete_report/$")

MAX_LAG = 3  # days; a report made later than this after its analysis date could have seen the outcome
# The report's price must be this close to a close in the sessions up to its analysis date. Some reports quote an
# index level or a per-share figure as the price.
PRICE_TOLERANCE = 0.05
PRICE_SESSIONS = 5
MIN_TARGET_MOVE = 0.01  # a target closer than this forecasts no move, so reaching it says nothing
MAX_TARGET_RATIO = 3  # a target this many times the price, or less, is another figure misread as one
MARKET = "SPY"
BETA_SESSIONS, MIN_BETA_SESSIONS = 126, 60
RISK_SESSIONS, MIN_RISK_SESSIONS = 63, 20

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


@dataclass(slots=True)
class Settled:
    forecast: Forecast
    end_day: int
    start: float
    target: float | None
    end: float
    daily: list[float]  # returns beyond beta x the market's, from the first close after the report
    risk: float | None  # expected standard deviation of the log price change over the horizon
    reached: bool | None
    reach_chance: float | None

    @property
    def change(self):
        return self.end / self.start - 1

    @property
    def adjusted(self):
        return sum(self.daily) if self.daily else None

    @property
    def side(self):
        rating = self.forecast.rating
        return 1 if rating in ("Buy", "Overweight") else -1 if rating in ("Underweight", "Sell") else 0

    @property
    def month(self):
        return date.fromordinal(self.forecast.day).strftime("%Y-%m")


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


def parse_index(html):
    """One forecast per ticker, model and analysis date. Fails if the tables' columns change."""
    def ordinal(digits):
        return date.fromisoformat(f"{digits[:4]}-{digits[4:6]}-{digits[6:]}").toordinal()

    parser, forecasts = _Tables(), {}
    parser.feed(html)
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


# ---------------------------------------------------------------- settlement

def end_day(day, horizon):
    """The last day of a horizon in days or months. A month-end start stays inside the target month."""
    unit, count = horizon
    if unit == "days":
        return day + count
    start = date.fromordinal(day)
    year, month = divmod(start.year * 12 + start.month - 1 + count, 12)
    return date(year, month + 1, min(start.day, calendar.monthrange(year, month + 1)[1])).toordinal()


def reach_chance(move, daily_risk, sessions):
    """Chance that one of `sessions` daily closes reaches a target when log prices have no trend.

    Twice the chance of ending beyond it (reflection principle), with the target moved 0.5826 daily deviations away
    because only closes count (Broadie, Glasserman and Kou, 1997).
    """
    distance = (abs(math.log(1 + move)) + 0.5826 * daily_risk) / (daily_risk * math.sqrt(sessions))
    return math.erfc(distance / math.sqrt(2))


def _daily_risk(closes, base):
    """Root mean square daily log return over the sessions ending at `base`."""
    first = max(1, base - RISK_SESSIONS + 1)
    if base - first + 1 < MIN_RISK_SESSIONS:
        return None
    return math.sqrt(sum(math.log(closes[i] / closes[i - 1]) ** 2 for i in range(first, base + 1)) / (base - first + 1)) or None


def _paired(stock, market, i):
    """The stock's and the market's return into session `i`; None when the market lacks a close."""
    before, after = market.get(stock.days[i - 1]), market.get(stock.days[i])
    return (stock.closes[i] / stock.closes[i - 1] - 1, after / before - 1) if before and after else None


def _beta(stock, market, base):
    """Market beta over the sessions ending at `base`, pulled a third of the way to 1 (Blume, 1975)."""
    pairs = [p for i in range(max(1, base - BETA_SESSIONS + 1), base + 1) if (p := _paired(stock, market, i))]
    if len(pairs) < MIN_BETA_SESSIONS:
        return 1.0
    own, other = (sum(column) / len(pairs) for column in zip(*pairs))
    spread = sum((m - other) ** 2 for _, m in pairs)
    return 1 / 3 + 2 / 3 * sum((s - own) * (m - other) for s, m in pairs) / spread if spread else 1.0


def settle(forecasts, series, today):
    """Settled forecasts, newest end first, and how many were left out for each reason.

    Every close in `series` is final, and horizons that ended before `today` have passed.
    """
    settled, left_out = [], dict.fromkeys(("open", "no_horizon", "late", "no_prices", "price_mismatch"), 0)
    market = dict(zip(series[MARKET].days, series[MARKET].closes))
    for f in forecasts:
        if not f.horizon:
            left_out["no_horizon"] += 1
            continue
        unit, count = f.horizon
        end = None if unit == "sessions" else end_day(f.day, f.horizon)
        if end is not None and end >= today:
            left_out["open"] += 1
            continue
        stock = series.get(f.ticker)
        base = bisect.bisect_right(stock.days, f.day) - 1 if stock else -1
        if base < 0:
            left_out["open" if end is None and f.day + count >= today else "no_prices"] += 1
            continue
        last = base + count if end is None else bisect.bisect_right(stock.days, end) - 1
        # A stock without the market's last bar may still get the one its horizon ends on.
        if last >= len(stock.days) or last == len(stock.days) - 1 and stock.days[-1] < series[MARKET].days[-1]:
            left_out["open"] += 1
            continue
        if f.made - f.day > MAX_LAG:
            left_out["late"] += 1
            continue
        factor = math.prod(ratio for day, ratio in stock.splits if day > f.day)  # closes are split-adjusted
        start = f.price / factor if f.price else None
        recent = stock.closes[max(0, base - PRICE_SESSIONS + 1): base + 1]
        if not start or not any(abs(start / close - 1) <= PRICE_TOLERANCE for close in recent):
            left_out["price_mismatch"] += 1
            continue
        target = f.target if f.target and abs(math.log(f.target / f.price)) < math.log(MAX_TARGET_RATIO) else None
        target = target / factor if target else None
        first = bisect.bisect_right(stock.days, max(f.day, f.made))  # the first close after the report
        path = stock.closes[first: last + 1]
        daily = []
        if f.ticker != MARKET:
            beta = _beta(stock, market, base)
            daily = [own - beta * other for i in range(first + 1, last + 1) if (p := _paired(stock, market, i))
                     for own, other in (p,)]
        risk = _daily_risk(stock.closes, base)
        scored = target and abs(target / start - 1) >= MIN_TARGET_MOVE and path
        settled.append(Settled(
            f, stock.days[last] if end is None else end, start, target, stock.closes[last], daily,
            risk * math.sqrt(len(path)) if risk and path else None,
            any(c >= target if target > start else c <= target for c in path) if scored else None,
            reach_chance(target / start - 1, risk, len(path)) if scored and risk else None))
    settled.sort(key=lambda s: (-s.end_day, -s.forecast.day, s.forecast.ticker, s.forecast.model))
    return settled, left_out
