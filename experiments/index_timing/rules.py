"""Indicator values and the per-session risk regime and buy-side conditions for the timing studies."""

import math

YEAR = 252
MAX_CARRY = 3
RSI_LOOKBACK = 2
RSI_OVERSOLD = 10

AVERAGE = 200
# The regime turns higher-risk 1% below the 200-day average and normal 1% above it, keeping its state between.
BAND = 0.01
HIGH = 252
DIP_SESSIONS = 21
BUY_SIDE = ["vrp", "fear", "oversold", "weeklyTd", "firstDip"]

INDICES = [
    {"symbol": "SPX", "name": "S&P 500", "yahoo": "^GSPC",
     "volatility": {"symbol": "^VIX", "fear": 30, "calm": 15}},
    {"symbol": "NDX", "name": "Nasdaq-100", "yahoo": "^NDX",
     "volatility": {"symbol": "^VXN", "fear": 33, "calm": 18}},
    {"symbol": "SOX", "name": "PHLX Semiconductor", "yahoo": "^SOX",
     "volatility": {"symbol": "VXSMH", "fear": 59, "calm": 32}},
]
MARKET = ["^VIX", "^VXN", "^VIX3M", "HYG", "IEF", "^TNX", "^IRX", "VXSMH", "FEAR_GREED"]

# Each instrument's conditions, pullback depth and evidence key. SOX leaves out the volatility conditions.
PLANS = {
    "SPX": {"conditions": BUY_SIDE, "dip": 0.05, "evidence": "SPX"},
    "NDX": {"conditions": BUY_SIDE, "dip": 0.1, "evidence": "NDX"},
    "SOX": {"conditions": ["oversold", "weeklyTd", "firstDip"], "dip": 0.1, "evidence": None},
}
TICKER_PLAN = {"conditions": ["oversold", "weeklyTd"], "dip": None, "evidence": None}

# A rise or fall of 60% in log terms reversed within five sessions marks the sessions between as unadjusted.
JUMP = math.log(1.6)
REVERSAL_SESSIONS = 5
SPLIT_SESSIONS = 5


def mean(values):
    total = 0.0
    for value in values:
        total += value
    return total / len(values)


def plan_of(instrument):
    if instrument.get("volatility") and instrument["symbol"] in PLANS:
        return PLANS[instrument["symbol"]]
    return TICKER_PLAN


def setup_step(count, close, earlier):
    if close > earlier:
        return max(count, 0) + 1
    if close < earlier:
        return min(count, 0) - 1
    return 0


def signal_of(value, bands):
    def within(band):
        if band is None:
            return False
        if "above" in band:
            return value >= band["above"]
        return value <= band["below"]
    if within(bands.get("bullish")):
        return "bullish"
    if within(bands.get("bearish")):
        return "bearish"
    return "neutral"


def rsi_series(closes, n):
    series = [None]
    gain = 0.0
    loss = 0.0
    for index in range(1, len(closes)):
        change = closes[index] - closes[index - 1]
        up = max(change, 0.0)
        down = max(-change, 0.0)
        if index <= n:
            gain += up / n
            loss += down / n
        else:
            gain = (gain * (n - 1) + up) / n
            loss = (loss * (n - 1) + down) / n
        series.append(100.0 if loss == 0 else 100 - 100 / (1 + gain / loss))
    return series


def setup_counts(closes):
    count = 0
    out = []
    for at, close in enumerate(closes):
        if at < 4:
            out.append(None)
            continue
        count = setup_step(count, close, closes[at - 4])
        out.append(count)
    return out


def weekly_setup_counts(days, closes):
    """Weekly setup as of each session, using the week so far against the fourth finished week earlier."""
    def week(day):
        return math.floor((day + 3) / 7)
    finished = []
    previous = 0
    count = None
    out = []
    for at, close in enumerate(closes):
        if at and week(days[at]) != week(days[at - 1]):
            finished.append(closes[at - 1])
            previous = count if count is not None else 0
        earlier = finished[len(finished) - 4] if len(finished) >= 4 else None
        count = None if earlier is None else setup_step(previous, close, earlier)
        out.append(count)
    return out


def align(series, days):
    if series is None:
        return None
    values = dict(zip(series["days"], series["closes"]))
    last = None
    carried = 0
    out = []
    for day in days:
        if day in values:
            last = values[day]
            carried = 0
        elif last is not None:
            carried += 1
            if carried > MAX_CARRY:
                last = None
        out.append(last)
    return out


def suspect_closes(series):
    days, closes = series["days"], series["closes"]
    ranges = []

    def change(at):
        return math.log(closes[at] / closes[at - 1])

    at = 1
    while at < len(closes):
        jump = change(at)
        if abs(jump) > JUMP:
            back = at + 1
            while back <= min(at + REVERSAL_SESSIONS, len(closes) - 1):
                back_change = change(back)
                if abs(back_change) > JUMP and (back_change > 0) != (jump > 0):
                    ranges.append({"from": at, "to": back - 1, "kind": "jump"})
                    at = back
                    break
                back += 1
        at += 1
    for split in series.get("splits") or []:
        found = next((index for index, session in enumerate(days) if session >= split["day"]), -1)
        if found >= 0 and found >= len(closes) - SPLIT_SESSIONS:
            ranges.append({"from": found, "to": len(closes) - 1, "kind": "split", "ratio": split["ratio"]})
    marked = [0] * len(closes)
    for item in ranges:
        for at in range(item["from"], min(item["to"] + 1, len(marked))):
            marked[at] = 1
    before = [0] * (len(closes) + 1)
    for at in range(len(closes)):
        before[at + 1] = before[at] + marked[at]

    def within(at, span):
        return before[at + 1] > before[max(0, at - span + 1)]

    return {"ranges": ranges, "within": within}


def realized_vol(returns, n, at):
    values = returns[at - n + 1: at + 1]
    average = mean(values)
    total = 0.0
    for value in values:
        total += (value - average) ** 2
    return math.sqrt(total / (len(values) - 1)) * math.sqrt(YEAR)


def rsi2_value(context, at):
    return None if at < RSI_LOOKBACK else context["rsi2"][at]


def vrp_value(context, at):
    volatility = context.get("volatility")
    aligned = volatility.get("aligned") if volatility else None
    if at < 22 or aligned is None or aligned[at] is None:
        return None
    return aligned[at] ** 2 - (realized_vol(context["returns"], 22, at) * 100) ** 2


def implied_vol_value(context, at):
    volatility = context.get("volatility")
    aligned = volatility.get("aligned") if volatility else None
    return None if aligned is None else aligned[at]


def td9_weekly_value(context, at):
    return context["setups"]["weekly"][at]


RULES = {
    "rsi2": {"value": rsi2_value, "bands": {"bullish": {"below": RSI_OVERSOLD}, "bearish": {"above": 90}}},
    "vrp": {"value": vrp_value},
    "impliedVol": {"value": implied_vol_value},
    "td9Weekly": {"value": td9_weekly_value},
}


def context_of(instrument, series, market_series):
    days, closes = series["days"], series["closes"]
    aligned = {symbol: align(market_series.get(symbol), days) for symbol in MARKET}
    volatility = instrument.get("volatility")
    return {
        "days": days,
        "closes": closes,
        "suspect": suspect_closes(series),
        "returns": [float("nan") if at == 0 else math.log(close / closes[at - 1])
                    for at, close in enumerate(closes)],
        "rsi2": rsi_series(closes, RSI_LOOKBACK),
        "setups": {"daily": setup_counts(closes), "weekly": weekly_setup_counts(days, closes)},
        "market": aligned,
        "volatility": {**volatility, "aligned": aligned[volatility["symbol"]]} if volatility else None,
    }


def rule_conditions(plan, context, rules):
    volatility = context.get("volatility")
    rsi = rules["rsi2"]
    oversold = rsi["bands"]["bullish"]["below"]
    available = {
        "vrp": {"id": "vrp", "value": lambda at: rules["vrp"]["value"](context, at),
                "met": lambda value: value >= 200},
        "oversold": {"id": "oversold", "value": lambda at: rsi["value"](context, at),
                     "met": lambda value: value <= oversold},
        "weeklyTd": {"id": "weeklyTd", "value": lambda at: rules["td9Weekly"]["value"](context, at),
                     "met": lambda value: value <= -9},
    }
    if volatility:
        available["fear"] = {"id": "fear", "value": lambda at: rules["impliedVol"]["value"](context, at),
                             "met": lambda value: value >= volatility["fear"]}
    return [available[id] for id in plan["conditions"] if id != "firstDip"]


def timing_series(instrument, context, rules):
    closes = context["closes"]
    n = len(closes)
    plan = plan_of(instrument)
    trend = [None] * n
    regime = [None] * n
    total = 0.0
    state = None
    for at in range(n):
        total += closes[at]
        if at >= AVERAGE:
            total -= closes[at - AVERAGE]
        if at < AVERAGE - 1:
            continue
        value = closes[at] / (total / AVERAGE) - 1
        if value <= -BAND:
            state = "risk"
        elif value >= BAND:
            state = "normal"
        elif state is None:
            state = "risk" if value < 0 else "normal"
        trend[at] = value
        regime[at] = state
    conditions = {}
    for rule in rule_conditions(plan, context, rules):
        flags = []
        for at in range(n):
            result = rule["value"](at)
            flags.append(None if result is None else rule["met"](result))
        conditions[rule["id"]] = flags
    touch = -1
    drawdown = None
    if plan["dip"] is not None:
        first_dip = [None] * n
        queue = [0] * n
        head = tail = 0
        armed = False
        until = -1
        for at in range(n):
            while tail > head and closes[queue[tail - 1]] <= closes[at]:
                tail -= 1
            queue[tail] = at
            tail += 1
            if queue[head] <= at - HIGH:
                head += 1
            if at < HIGH - 1:
                continue
            drawdown = closes[at] / closes[queue[head]] - 1
            if drawdown == 0:
                armed = True
            if armed and drawdown <= -plan["dip"]:
                armed = False
                touch = at
                until = at + DIP_SESSIONS - 1
            first_dip[at] = at <= until
        conditions["firstDip"] = first_dip
    return {"trend": trend, "regime": regime, "conditions": conditions, "touch": touch, "drawdown": drawdown}
