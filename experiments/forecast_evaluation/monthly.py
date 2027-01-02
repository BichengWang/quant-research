"""Record how the published forecasts did in one finished month.

    python3 -m experiments.forecast_evaluation.monthly                  # last month
    python3 -m experiments.forecast_evaluation.monthly --month 2026-11

Writes `<month>/index.html` and `<month>/summary.json`, and rebuilds the list of months. The evaluation is the one of
`evaluate.py` as it stood at the month's last close. A month that already has a report is not rewritten, so later
price revisions cannot change the record. `.github/workflows/monthly-evaluation.yml` runs this on the 1st.
"""

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from experiments.forecast_evaluation.evaluate import (
    evaluate_through,
    last_session_day,
    rounded,
)
from quant_research.report import Column, Report, Section, Table

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "pages" / "research" / "forecast-evaluation" / "monthly"
CALLS = 5  # best and worst ended ratings to list
DISCLAIMER = ("The forecasts are AI-generated research published for testing and information only; "
              "this report is not financial or investment advice.")
MEASURES = {  # id -> label, and whether the value is a share
    "rating_return": ("Return from following the ratings", True),
    "rating_spread": ("Buy ratings minus sell ratings", True),
    "hit_rate": ("Ratings on the right side of the market", True),
    "rank_correlation": ("Rank correlation of targets and returns (IC)", False),
    "target_hits": ("Price targets reached", True),
    "target_accuracy": ("Target accuracy over assuming no change", True),
}
READINGS = {"better": "Better than chance", "worse": "Worse than chance", "unclear": "No clear difference",
            "few": "Too few to judge"}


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


def summarize(result, month):
    """What the report and the list of months need, from a whole evaluation."""
    book = result["all"]["portfolio"]
    lines = book["lines"] if book else []
    by_month = {line["name"]: monthly_returns(book["days"], line["growth"]) for line in lines}
    ended = [row for row in result["settled"] if row["end_date"][:7] == month]
    rated = [row for row in ended if row["right"] is not None]
    targets = [row for row in ended if row["reached"] is not None]
    models = []
    for name, view in result["models"].items():
        own = view["portfolio"]
        returns = monthly_returns(own["days"], own["lines"][0]["growth"]) if own else {}
        mine = [row for row in ended if row["model"] == name]
        if mine or month in returns:
            models.append({"model": name, "ended": len(mine), "right": sum(row["right"] is True for row in mine),
                           "rated": sum(row["right"] is not None for row in mine), "month": returns.get(month),
                           "total": own["lines"][0]["total"] if own else None})
    calls = sorted(({**{k: row[k] for k in ("ticker", "model", "date", "end_date", "rating", "change", "adjusted")},
                     "gain": row["adjusted"] if row["rating"] in ("Buy", "Overweight") else -row["adjusted"]}
                    for row in rated), key=lambda call: -call["gain"])
    return rounded({
        "month": month, "through": result["through"], "ended": len(ended),
        "rated": len(rated), "right": sum(row["right"] for row in rated),
        "targets": len(targets), "reached": sum(row["reached"] for row in targets),
        "ended_total": len(result["settled"]), "open": result["left_out"]["open"],
        "months": [{"month": m, **{name: returns.get(m) for name, returns in by_month.items()}}
                   for m in (by_month[lines[0]["name"]] if lines else ())],
        "totals": {line["name"]: {k: line[k] for k in ("total", "volatility", "sharpe", "drawdown")} for line in lines},
        "portfolio": {k: book[k] for k in ("trades", "positions", "net", "beta", "alpha_t")} if book else None,
        "scorecard": result["all"]["scorecard"], "models": sorted(models, key=lambda m: (-m["ended"], m["model"])),
        "best": calls[:CALLS], "worst": calls[CALLS:][-CALLS:][::-1]})


# ---------------------------------------------------------------- pages

def percent(value):
    return "no result" if value is None else f"{value:+.1%}".replace("-", "−")


def measured(value, share=False, digits=2):
    return "—" if value is None else (f"{value:.1%}" if share else f"{value:.{digits}f}").replace("-", "−")


def returns_table(rows, first):
    names = [name for name in rows[0] if name != "month"]
    return Table((first, *(Column(name, name, "signed_percent", "Return in the month, dividends included" + (
        "; after 10 basis points of every traded dollar" if name == "Ratings portfolio" else "; bought and held")) for name in names)),
        [{**row, "month": label(row["month"])} for row in rows])


def report(summary, before):
    month = summary["month"]
    now = next((row for row in summary["months"] if row["month"] == month), {})
    funds = [name for name in summary["totals"] if name != "Ratings portfolio"]
    judged = [m for m in summary["scorecard"] if m["reading"] != "few"]
    clear = [f"{MEASURES[m['id']][0].lower()} ({READINGS[m['reading']].lower()})" for m in judged if m["reading"] != "unclear"]
    lead = (f"The ratings portfolio returned {percent(now.get('Ratings portfolio'))} in {label(month)}, against "
            + ", ".join(f"{percent(now.get(name))} for {name}" for name in funds) + "."
            if now else f"There was no ratings portfolio in {label(month)}.")
    skill = ("There are too few ended forecasts to tell skill from luck." if not judged
             else f"Since the start, clearly different from chance: {'; '.join(clear)}." if clear
             else f"Since the start, none of the {len(judged)} measures that can be judged differs clearly from chance.")
    previous = {m["id"]: m for m in before["scorecard"]} if before else {}
    sections = []
    if summary["months"]:
        sections.append(Section("Returns by month", (("The portfolio trades every published rating at the next open and pays costs. "
                        "The first month is partial."),), returns_table(summary["months"], Column("month", "Month", definition="Calendar month"))))
        book = summary["portfolio"]
        sections.append(Section("Since the start", (
            (f"The portfolio made {book['trades']} trades and was {abs(book['net']):.0%} net {'short' if book['net'] < 0 else 'long'} on average, "
            f"with a beta to SPY of {measured(book['beta'], digits=1)}. Beyond the market's move its t-statistic is "
            f"{measured(book['alpha_t'], digits=1)}; about 2 is needed to rule out luck."),),
            Table((Column("name", "Investment", definition="The ratings portfolio, or a fund held over the same days"),
                   Column("total", "Total return", "signed_percent", "Value at the last close ÷ value at the first open − 1"),
                   Column("volatility", "Volatility", "percent", "Standard deviation of daily returns × √252"),
                   Column("sharpe", "Sharpe", "ratio", "Mean daily return ÷ standard deviation of daily returns × √252"),
                   Column("drawdown", "Largest drop", "percent", "Largest fall from a previous high")),
                  [{"name": name, **line} for name, line in summary["totals"].items()])))
    sections.append(Section("Skill against chance", (f"All {summary['ended_total']} forecasts that had ended by {summary['through']}.",), Table((
        Column("name", "Measure", definition="What is compared with chance; the study explains each"),
        Column("count", "Forecasts", "int", "Ended forecasts the measure uses"),
        Column("value", "Result", definition="The measure's value"),
        Column("chance", "By chance", definition="What the same ratings or targets would get without any knowledge"),
        Column("range", "95% range of the difference", definition="Range for the result less chance, allowing for shared tickers and months"),
        Column("reading", "Reading", definition="Corrected for testing six measures together"),
        Column("before", "Result a month earlier", definition="From the previous monthly report, when there is one")), [{
            "name": MEASURES[m["id"]][0], "count": m["count"], "value": measured(m["value"], MEASURES[m["id"]][1]),
            "chance": measured(m["chance"], MEASURES[m["id"]][1]),
            "range": f"{measured(m['low'], MEASURES[m['id']][1])} to {measured(m['high'], MEASURES[m['id']][1])}" if m["low"] is not None else "—",
            "reading": READINGS[m["reading"]],
            "before": measured(previous[m["id"]]["value"], MEASURES[m["id"]][1]) if m["id"] in previous else "—",
        } for m in summary["scorecard"]])))
    if summary["models"]:
        sections.append(Section("Models", ("Models covered different stocks and dates, so this is not a ranking.",), Table((
            Column("model", "Model", definition="Model that wrote the forecasts"),
            Column("ended", "Ended this month", "int", "Its forecasts whose horizon ended in the month"),
            Column("rated", "Buys and sells", "int", "Those of them rated Buy, Overweight, Underweight or Sell, except on SPY"),
            Column("right", "Right", "int", "Of those, how many were on the right side of the market"),
            Column("month", "Portfolio this month", "signed_percent", "Return in the month of a portfolio of its ratings alone, after costs"),
            Column("total", "Portfolio since its start", "signed_percent", "The same since its first rating")), summary["models"])))
    columns = (Column("ticker", "Ticker", definition="Stock or fund forecast"), Column("model", "Model", definition="Model that wrote the forecasts"),
               Column("date", "Forecast date", definition="Analysis date of the report"), Column("end_date", "Ended", definition="Last day of its horizon"),
               Column("rating", "Rating", definition="The report's final rating"),
               Column("change", "Price change", "signed_percent", "From the report's price to the last close of the horizon"),
               Column("adjusted", "Against market", "signed_percent", "Sum of daily returns less beta times SPY's, from the first close after the report"))
    for title, calls in (("Best ratings that ended", summary["best"]), ("Worst ratings that ended", summary["worst"])):
        if calls:
            sections.append(Section(title, table=Table(columns, calls)))
    return Report(f"Forecast evaluation, {label(month)}", (
        lead, (f"{summary['ended']} forecasts ended in the month. {summary['right']} of {summary['rated']} buy and sell ratings were on the "
              f"right side of the market, and {summary['reached']} of {summary['targets']} price targets were reached."), skill),
        tuple(sections), (("Data (JSON)", "summary.json"), ("All months", "../index.html"), ("Method", "../../index.html")),
        "Monthly report", f"Prices through {summary['through']}. {DISCLAIMER}")


def month_list(summaries):
    """The list of reports, newest first."""
    rows = [next((row for row in s["months"] if row["month"] == s["month"]), {"month": s["month"]}) for s in summaries]
    links = " · ".join(f'<a href="{s["month"]}/index.html">{label(s["month"])}</a>' for s in summaries)
    widest = max(rows, key=len)
    return Report("Monthly forecast evaluations", (
        ("How a portfolio of the AI ratings published on altairworld.com did each month, beside three funds. "
        "A new report is added on the first of every month."),), (
        Section("Reports", notes=(links,)),
        Section("Returns", table=returns_table([{name: row.get(name) for name in widest} for row in rows],
                                               Column("month", "Month", definition="Calendar month")))),
        (("Method and latest study", "../index.html"),), "Forecast evaluation", DISCLAIMER)


def write(result, month, output):
    summary = summarize(result, month)
    folder = output / month
    folder.mkdir(parents=True)
    saved = {path.parent.name: json.loads(path.read_text(encoding="utf-8")) for path in output.glob("*/summary.json")}
    earlier = f"{date.fromisoformat(f'{month}-01') - timedelta(days=1):%Y-%m}"
    (folder / "index.html").write_text(report(summary, saved.get(earlier)).html("../../../../"), encoding="utf-8")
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
    summary = write(evaluate_through(end), args.month, args.output_dir)
    print(f"{args.month}: {summary['ended']} forecasts ended; returns {summary['months'][-1:]}")


if __name__ == "__main__":
    main()
