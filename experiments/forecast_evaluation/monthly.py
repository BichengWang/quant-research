"""Record how the forecast strategy did in one finished month.

    uv run --no-project --python 3.13 --with-requirements experiments/forecast_evaluation/requirements.txt \
        python -m experiments.forecast_evaluation.monthly --month 2026-11  # default: last month

Writes `<month>/index.html` and `<month>/summary.json`, and rebuilds the list of months. The evaluation is the one of
`pipeline.py` as it stood at the month's last close. A month that already has a report is not rewritten, so later
price revisions cannot change the record. `.github/workflows/monthly-evaluation.yml` runs this on the 1st.
"""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from experiments.forecast_evaluation.metrics import GROUPS
from experiments.forecast_evaluation.pipeline import evaluate_through
from experiments.forecast_evaluation.prices import last_session_day
from experiments.forecast_evaluation.report import NAME, build
from quant_research.report import Column, Report, Section, Table

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "pages" / "research" / "forecast-evaluation" / "monthly"
LISTED = 5  # most and least profitable positions to list
DISCLAIMER = ("The forecasts are AI-generated research published for testing and information only; "
              "this report is not financial or investment advice.")
FORECASTS = {  # id -> label, and whether the value is a share
    "directed_return": ("Market-adjusted return in the rating's direction", True),
    "spread": ("Buys' market-adjusted return less sells'", True),
    "rank_correlation": ("Rank correlation of expected and realized return (IC)", False),
    "slope": ("Realized return per 1% of expected return", False),
    "error_reduction": ("Forecast error saved against assuming no change", True),
}


def last_day(month):
    return (date.fromisoformat(f"{month}-01") + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def label(month):
    return f"{date.fromisoformat(f'{month}-01'):%B %Y}"


def monthly_returns(days, growth):
    """Return in each calendar month of a line whose `growth` starts from 1."""
    closes = {}
    for day, value in zip(days[1:], growth[1:], strict=True):
        closes[day[:7]] = value
    returns, before = {}, growth[0]
    for month, value in closes.items():
        returns[month], before = value / before - 1, value
    return returns


def summarize(report, month):
    """What the page and the list of months need, from a whole report."""
    book = report["all"]["account"]
    lines = book["lines"] if book else []
    by_month = {line["name"]: monthly_returns(book["days"], line["growth"]) for line in lines}
    models = []
    for name, view in report["models"].items():
        if own := view["account"]:
            models.append({"model": name, "month": monthly_returns(own["days"], own["lines"][0]["growth"]).get(month),
                           **{k: own["lines"][0][k] for k in ("total", "volatility", "sharpe", "drawdown")}})
    closed = sorted((row for row in report["trades"] if row["exit"] and row["exit"][:7] == month), key=lambda row: -row["profit"])
    return {
        "month": month, "strategy": report["strategy"], "through": report["through"], "published": report["published"], "ended": report["all"]["ended"],
        "months": [{"month": m, **{name: returns.get(m) for name, returns in by_month.items()}}
                   for m in (by_month[NAME] if lines else ())],
        "lines": [{k: v for k, v in line.items() if k != "growth"} for line in lines],
        "statistics": book["statistics"] if book else None, "trades": book["trades"] if book else [],
        "exposure": book["months"] if book else [], "profit_groups": book["groups"] if book else [], "forecast_groups": report["all"]["groups"],
        "forecasts": report["all"]["forecasts"], "expected": report["all"]["expected"], "variants": report["all"]["variants"],
        "models": sorted(models, key=lambda m: -m["total"]), "closed": len(closed),
        "best": [row for row in closed[:LISTED] if row["profit"] > 0],
        "worst": [row for row in closed[::-1][:LISTED] if row["profit"] < 0]}


# ---------------------------------------------------------------- pages

def percent(value):
    return "no result" if value is None else f"{value:+.1%}".replace("-", "−")


def measured(value, share=False, digits=2):
    return "—" if value is None else (f"{value:.1%}" if share else f"{value:.{digits}f}").replace("-", "−")


def spanned(low, high, share=False):
    return "—" if low is None else f"{measured(low, share)} to {measured(high, share)}"


def returns_table(rows, first):
    names = [name for name in rows[0] if name != "month"]
    return Table((first, *(Column(name, name, "signed_percent", "Return in the month, dividends included; " + (
        "after trading costs and the fee on shorted stock" if name == NAME else "bought and held")) for name in names)),
        [{**row, "month": label(row["month"])} for row in rows])


TOTAL = Column("total", "Total return", "signed_percent", "Value at the last close ÷ value at the first open − 1")
VOLATILITY = Column("volatility", "Volatility", "percent", "Standard deviation of daily returns × √252")
SHARPE = Column("sharpe", "Sharpe", "ratio", "Mean daily return ÷ standard deviation of daily returns × √252")
GROUP = Column("group", "Group", definition="Tickers grouped by theme; each is in one group")
GROUP_NOTE = " ".join(f"{name}: {', '.join(tickers)}." for name, tickers in GROUPS.items()) + " Other: the rest."
DRAWDOWN = Column("drawdown", "Largest drop", "percent", "Largest fall from a previous high")


def strategy_sections(summary):
    s = summary["statistics"]
    rows = [
        ("Sharpe ratio, 95% range", spanned(s.get("sharpe_low"), s.get("sharpe_high"))),
        ("Alpha against SPY, a year", measured(s.get("alpha"), True)), ("t-statistic of alpha", measured(s.get("alpha_t"))),
        ("Beta to SPY", measured(s.get("beta"))), ("Average of the worst 5% of days", measured(s["worst_days"], True)),
        ("Skew / excess kurtosis", f"{measured(s.get('skew'))} / {measured(s.get('kurtosis'))}"),
        ("Long plus short, average share of equity", measured(s["gross"], True)), ("Long less short", measured(s["net"], True)),
        ("Stocks held, average", measured(s["positions"], digits=0)), ("Traded value a year ÷ equity", measured(s["turnover"], digits=1)),
        ("Trading costs paid, share of equity", measured(s["cost"], True))]
    return [
        Section("Returns by month", ("The first month is partial.",), returns_table(
            summary["months"], Column("month", "Month", definition="Calendar month"))),
        Section("Strategy and funds since the start", table=Table((
            Column("name", "Investment", definition="The strategy, or a fund bought at its first open and held"), TOTAL, VOLATILITY, SHARPE,
            Column("sortino", "Sortino", "ratio", "Mean daily return ÷ root mean square of daily losses × √252"), DRAWDOWN,
            Column("calmar", "Calmar", "ratio", "Yearly return ÷ largest drop")), summary["lines"])),
        Section("Strategy statistics since the start", table=Table((
            Column("name", "Statistic", definition="Measured on daily returns and closing positions"),
            Column("value", "Value", definition="From the first trade to the month's last close")),
            [{"name": name, "value": value} for name, value in rows])),
        Section("Positions since the start", ("Open positions are counted at the last close.",), Table((
            Column("name", "Side", definition="Long positions gain when the stock rises, short ones when it falls"),
            Column("trades", "Positions", "int", "From the first share to the last one"),
            Column("profit", "Profit", "signed_percent", "Sum of daily profit ÷ the day's starting equity, after trading costs"),
            Column("mean_return", "Mean return", "signed_percent", "Profit ÷ the position's average weight, averaged over positions"),
            Column("median_return", "Median return", "signed_percent", "The middle position's return"),
            Column("payoff", "Gain ÷ loss", "ratio", "Average profit of profitable positions ÷ average loss of the others"),
            Column("profit_factor", "Profit factor", "ratio", "Total gains ÷ total losses"),
            Column("sessions", "Sessions held", "ratio", "Average sessions from entry to exit")), summary["trades"])),
        Section("Money at work by month", ("The strategy invests only where a forecast is live, so its swings grow with the number of stocks covered.",), Table((
            Column("month", "Month", definition="Calendar month"), Column("return", "Return", "signed_percent", "Return in the month, after costs"), VOLATILITY,
            Column("gross", "Invested", "percent", "Long plus short positions ÷ equity, average of daily closes"),
            Column("net", "Long less short", "signed_percent", "Long less short positions ÷ equity, average of daily closes"),
            Column("positions", "Stocks held", "ratio", "Average number of stocks held at the close")),
            [{**row, "month": label(row["month"])} for row in summary["exposure"]])),
        Section("Profit by ticker group", (GROUP_NOTE,), Table((
            GROUP, Column("tickers", "Tickers", "int", "Different tickers in the row"),
            Column("trades", "Positions", "int", "From the first share to the last one"),
            Column("profit", "Profit", "signed_percent", "Sum of daily profit ÷ the day's starting equity, after trading costs"),
            Column("long", "From longs", "signed_percent", "Profit of long positions"),
            Column("short", "From shorts", "signed_percent", "Profit of short positions"),
            Column("mean_return", "Mean return", "signed_percent", "Profit ÷ the position's average weight, averaged over positions"),
            SHARPE, Column("alpha_t", "t of alpha", "ratio", "Alpha against SPY ÷ its standard error")), summary["profit_groups"])),
        Section("The strategy with one rule changed", table=Table((
            Column("name", "Change", definition="The rule that differs from the strategy"), TOTAL, VOLATILITY, SHARPE, DRAWDOWN,
            Column("alpha_t", "t of alpha", "ratio", "Alpha against SPY ÷ its standard error")), summary["variants"]))]


def report_page(summary):
    month = summary["month"]
    now = next((row for row in summary["months"] if row["month"] == month), None)
    sections = strategy_sections(summary) if summary["statistics"] else []
    sections.append(Section("Expected and realized returns", (
        f"The {summary['ended']} forecasts whose full horizon had passed by {summary['through']}.",), Table((
            Column("band", "Expected return", definition="Price target ÷ report price, in logs, grouped"),
            Column("count", "Forecasts", "int", "Ended forecasts in the group"),
            Column("expected", "Mean expected", "signed_percent", "Average log return the targets implied"),
            Column("realized", "Mean realized", "signed_percent", "Average log return to the horizon's last close"),
            Column("adjusted", "Against the market", "signed_percent", "Average return less beta times SPY's, from the first close after the report")),
            [{**band, "band": " to ".join(measured(x, True) if x is not None else word for x, word in ((band["low"], "Below"), (band["high"], "above")))
              if band["low"] is not None and band["high"] is not None else
              f"Below {measured(band['high'], True)}" if band["low"] is None else f"{measured(band['low'], True)} or more",
              "adjusted": band["adjusted"]["value"] if band["adjusted"] else None} for band in summary["expected"]])))
    sections.append(Section("Forecasts by ticker group", ("Ended forecasts with a price target.",), Table((
        GROUP, Column("count", "Forecasts", "int", "Ended forecasts in the row"),
        Column("expected", "Mean expected", "signed_percent", "Average log return the targets implied"),
        Column("realized", "Mean realized", "signed_percent", "Average log return to the horizon's last close"),
        Column("directed", "In the rating's direction", definition="Market-adjusted return, counted as a gain when it goes the rating's way"),
        Column("range", "95% range", definition="Allows for shared tickers and months"),
        Column("t", "t", definition="Value ÷ standard error"),
        Column("error", "Error saved", definition="Forecast error saved against assuming no change")), [{
            **row, "directed": measured(m.get("value"), True), "range": spanned(m.get("low"), m.get("high"), True), "t": measured(m.get("t")),
            "error": measured((row["error_reduction"] or {}).get("value"), True)}
            for row in summary["forecast_groups"] for m in (row["directed_return"] or {},)])))
    sections.append(Section("Forecast statistics", table=Table((
        Column("name", "Statistic", definition="The study defines each"), Column("count", "Forecasts", "int", "Ended forecasts used"),
        Column("value", "Value", definition="Estimate"), Column("range", "95% range", definition="Allows for shared tickers and months"),
        Column("t", "t", definition="Value ÷ standard error")), [{
            "name": FORECASTS[name][0], "count": m["count"], "value": measured(m["value"], FORECASTS[name][1]),
            "range": spanned(m["low"], m["high"], FORECASTS[name][1]), "t": measured(m["t"])}
            for name, m in summary["forecasts"].items() if m])))
    if summary["models"]:
        sections.append(Section("The strategy on each model's forecasts", (
            "Models covered different stocks and dates, so this is not a ranking.",), Table((
                Column("model", "Model", definition="Model that wrote the forecasts"),
                Column("month", "This month", "signed_percent", "Return in the month, after costs"), TOTAL, VOLATILITY, SHARPE, DRAWDOWN),
                summary["models"])))
    columns = (Column("ticker", "Ticker", definition="Stock or fund"), Column("side", "Side", definition="Long or short"),
               Column("entry", "Entry", definition="Session of the first trade"), Column("exit", "Exit", definition="Session of the last trade"),
               Column("weight", "Average weight", "percent", "Average share of equity at the close"),
               Column("return", "Return", "signed_percent", "Profit ÷ average weight"),
               Column("profit", "Profit", "signed_percent", "Sum of daily profit ÷ the day's starting equity"))
    for title, rows in (("Largest gains closed this month", summary["best"]), ("Largest losses closed this month", summary["worst"])):
        if rows:
            sections.append(Section(title, table=Table(columns, [{**row, "side": "Long" if row["side"] > 0 else "Short"} for row in rows])))
    lead = (f"The forecast strategy returned {percent(now[NAME])} in {label(month)}, against "
            + ", ".join(f"{percent(value)} for {name}" for name, value in now.items() if name not in ("month", NAME)) + "."
            if now else f"The forecast strategy held nothing in {label(month)}.")
    s = summary["statistics"]
    since = (f"Since its first trade it returned {percent(s['total'])} with {measured(s['volatility'], True)} yearly volatility and a Sharpe ratio of "
             f"{measured(s['sharpe'])}" + (f" (95% range {spanned(s['sharpe_low'], s['sharpe_high'])}). Its alpha against SPY has a t-statistic of "
             f"{measured(s['alpha_t'])}; about 2 is needed to rule out luck." if "alpha_t" in s else ".") if s else "It is too new to measure.")
    version = summary["strategy"]
    return Report(f"Forecast strategy, {label(month)}", (lead, since), tuple(sections),
                  (("Data (JSON)", "summary.json"), ("All months", "../index.html"), ("Strategy and method", "../../index.html"),
                   *([(f"Strategy code, SHA-256 {version['hash'][:12]}", version["url"])] if version["url"] else [])),
                  "Monthly report", f"Prices through {summary['through']}. {DISCLAIMER}")


def month_list(summaries):
    """The list of reports, newest first."""
    rows = [next((row for row in s["months"] if row["month"] == s["month"]), {"month": s["month"]}) for s in summaries]
    links = " · ".join(f'<a href="{s["month"]}/index.html">{label(s["month"])}</a>' for s in summaries)
    widest = max(rows, key=len)
    return Report("Monthly forecast evaluations", (
        ("What trading the AI forecasts published on altairworld.com returned each month, beside three funds. "
        "A new report is added on the first of every month."),), (
        Section("Reports", notes=(links,)),
        Section("Returns", table=returns_table([{name: row.get(name) for name in widest} for row in rows],
                                               Column("month", "Month", definition="Calendar month")))),
        (("Method and latest study", "../index.html"),), "Forecast evaluation", DISCLAIMER)


def write(report, month, output):
    summary = summarize(report, month)
    folder = output / month
    folder.mkdir(parents=True)
    saved = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in output.glob("*/summary.json")}
    (folder / "index.html").write_text(report_page(summary).html("../../../../"), encoding="utf-8")
    (folder / "summary.json").write_text(json.dumps(summary, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    saved[month] = summary
    (output / "index.html").write_text(month_list([saved[m] for m in sorted(saved, reverse=True)]).html("../../../"), encoding="utf-8")
    return summary


def main():
    last = f"{last_session_day().replace(day=1) - timedelta(days=1):%Y-%m}"
    if last_session_day() == last_day(f"{last_session_day():%Y-%m}"):  # the month's last day has closed
        last = f"{last_session_day():%Y-%m}"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--month", default=last, help="finished month, YYYY-MM (default: last month)")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        end = last_day(args.month)
    except ValueError:
        parser.error("--month must be YYYY-MM")
    if end > last_session_day():
        parser.error(f"{args.month} has not finished")
    if (args.output_dir / args.month).exists():
        print(f"{args.month} already has a report.")
        return
    summary = write(build(evaluate_through(end)), args.month, args.output_dir)
    print(f"{args.month}: returns {summary['months'][-1:]}")


if __name__ == "__main__":
    main()
