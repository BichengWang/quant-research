"""Compare prompt versions with the site's settlement rules and scorecard."""

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict, deque
from contextlib import redirect_stdout
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from statistics import fmean

from experiments.forecast_evaluation import evaluate, skill
from experiments.forecast_evaluation.forecasts import MARKET, RATINGS, Forecast, parse_horizon, settle


def at_mark(forecasts, closes, end, sessions):
    """Ignore stated horizons, including absent ones, so every forecast gets the same clock."""
    return settle([replace(f, horizon=("sessions", sessions)) for f in forecasts], closes, end.toordinal() + 1)[0]


def marks(forecasts, closes, end, sessions):
    return [{"sessions": n, "scorecard": evaluate.scorecard(at_mark(forecasts, closes, end, n))} for n in sessions]


def cells(forecasts, closes, end, runs, models, per_model, seed):
    """Choose reproducible replay inputs without exposing their outcomes."""
    candidates = [r.forecast for r in at_mark(forecasts, closes, end, 42) if r.daily and r.forecast.rating in RATINGS
                  and (runs / r.forecast.url.removesuffix("/complete_report/") / "5_portfolio/decision.md").is_file()]
    candidates.sort(key=lambda f: hashlib.sha256(f"{seed}|{f.url.removesuffix('/complete_report/')}".encode()).hexdigest())
    result = []
    for model in models:
        seen = set()
        for f in candidates:
            if len(seen) >= per_model:
                break
            if f.model == model and f.ticker not in seen:
                result.append(f.url.removesuffix("/complete_report/"))
                seen.add(f.ticker)
    return result


def write_track_record(output, forecasts, closes, end, sessions):
    """Every rating with its result after `sessions`, for the agents that make the next forecasts.

    Ratings without a usable result keep nulls, so a reader can also see how one-sided the latest ones are.
    Ratings of the market itself are left out: it cannot do better or worse than itself.
    """
    results = {r.forecast.url: r for r in at_mark(forecasts, closes, end, sessions) if r.daily}
    rows = []
    for f in sorted(forecasts, key=lambda f: (f.day, f.ticker, f.model, f.url)):
        if f.rating and f.ticker != MARKET:
            r = results.get(f.url)
            rows.append({"ticker": f.ticker, "model": f.model, "date": str(date.fromordinal(f.day)),
                         "end_date": str(date.fromordinal(r.end_day)) if r else None, "rating": f.rating,
                         "adjusted": r.adjusted if r else None})
    result = evaluate.rounded({"sessions": sessions, "through": str(date.fromordinal(closes[MARKET].days[-1])), "rows": rows})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8")


def read_decisions(path):
    """Retries replace the previous decision for a cell."""
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            found[row["cell"]] = row
    return list(found.values())


def side(row):
    rating = row["rating"]
    return 1 if rating in ("Buy", "Overweight") else -1 if rating in ("Underweight", "Sell") else 0


def summary(rows):
    ratings = Counter(r["rating"] for r in rows if r["rating"] in RATINGS)
    rated = sum(ratings.values())
    shares = {name: sum(ratings[r] for r in names) / rated if rated else None for name, names in (
        ("long", ("Buy", "Overweight")), ("short", ("Underweight", "Sell")), ("Hold", ("Hold",)))}
    inside, bad = 0, 0
    for row in rows:
        horizon = parse_horizon(row["horizon_text"])
        valid = horizon is not None and 28 <= horizon[1] * {"sessions": 1.4, "days": 1, "months": 30.4}[horizon[0]] <= 93
        inside += valid
        bad += row["error"] is not None or not valid
    return {"rows": len(rows), "errors": sum(r["error"] is not None for r in rows),
            "ratings": {r: ratings[r] for r in RATINGS}, "rated": rated, **shares,
            "larger_side": max(shares["long"], shares["short"]) if rated else None, "horizon_inside": inside, "horizon_bad": bad}


def pair_rows(control, version):
    """Use run identity for replays, or analysis identity when the files have disjoint runs."""
    by_cell = {r["cell"]: r for r in version}
    if any(r["cell"] in by_cell for r in control):
        return [(r, by_cell[r["cell"]]) for r in control if r["cell"] in by_cell]
    by_date = defaultdict(deque)
    for row in version:
        by_date[row["ticker"], row["date"]].append(row)
    return [(r, matches.popleft()) for r in control if (matches := by_date[r["ticker"], r["date"]])]


def forecast(row):
    made = datetime.fromisoformat(row["made"])
    return Forecast(row["ticker"], row["model"], row["cell"], date.fromisoformat(row["date"]).toordinal(),
                    made.date().toordinal(), made.strftime("%H%M%S"), row["rating"], row["price"], row["target"],
                    row["confidence"], row["horizon_text"], parse_horizon(row["horizon_text"]))


def paired(pairs, outcomes):
    """The change with the sample's average return removed, and the chance of one this low or lower without any harm."""
    used = [(a["ticker"], side(b) - side(a), outcomes[a["cell"]]) for a, b in pairs
            if a["cell"] in outcomes and all(r["rating"] in RATINGS and r["error"] is None for r in (a, b))]
    result = {"pairs": len(pairs), "settled": sum(a["cell"] in outcomes for a, _ in pairs), "scored": len(used),
              "changed_side": sum(x != 0 for _, x, _ in used),
              "change": None, "se": None, "p": None, "tickers": len({t for t, _, _ in used})}
    if not used:
        return result
    n, g = len(used), result["tickers"]
    mean_x, mean_a = fmean(x for _, x, _ in used), fmean(a for _, _, a in used)
    change = fmean(x * (a - mean_a) for _, x, a in used)
    result["change"] = change
    if g > 1:
        clusters = defaultdict(float)
        for ticker, x, a in used:
            clusters[ticker] += ((x - mean_x) * (a - mean_a) - change) / n
        error = math.sqrt(g / (g - 1) * sum(v * v for v in clusters.values()))
        tail = skill.p_value(change / error, g - 1) / 2 if error else 0.0 if change else 0.5
        result.update(se=error, p=tail if change < 0 else 1 - tail)
    return result


def rules(control, version, first):
    allowed = max(1, version["rows"] // 32)
    larger, before = version["larger_side"], control["larger_side"]
    return {
        "horizon": {"pass": version["horizon_bad"] <= allowed, "bad": version["horizon_bad"], "allowed": allowed,
                    "rows": version["rows"]},
        "two-sided": {"pass": larger is not None and (larger <= 0.60 + 1e-12 or before is not None
                      and before - larger >= 0.15 - 1e-12), "larger_side": larger, "control": before,
                      "reduction": before - larger if before is not None and larger is not None else None},
        "no-harm": {"pass": None if first["p"] is None else first["p"] >= 0.05, "change": first["change"],
                    "one_sided_p": first["p"]}}


def report(control, version, closes, end, sessions):
    pairs = pair_rows(control, version)
    forecasts = [forecast(a) for a, _ in pairs]
    results = [{"sessions": n, **paired(pairs, {r.forecast.url: r.adjusted for r in at_mark(forecasts, closes, end, n)
                                              if r.daily})} for n in sessions]
    before, after = summary(control), summary(version)
    return {"control": before, "version": after, "marks": results, "rules": rules(before, after, results[0])}


def session_marks(text):
    try:
        marks = [int(n) for n in text.split(",")]
        if min(marks) > 0:
            return marks
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("sessions must be positive integers separated by commas")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("marks", "cells", "track-record", "report"):
        command = commands.add_parser(name)
        if name in ("marks", "cells"):
            command.add_argument("--since", type=date.fromisoformat, required=name == "cells")
            command.add_argument("--until", type=date.fromisoformat, required=name == "cells")
        if name == "marks":
            command.add_argument("--end", type=date.fromisoformat, default=evaluate.last_session_day())
        if name in ("marks", "report"):
            command.add_argument("--sessions", type=session_marks, default=list(skill.CHECKPOINTS) if name == "marks" else [42])
        if name in ("cells", "track-record"):
            command.add_argument("--runs" if name == "cells" else "--output", type=Path, required=True)
        if name == "cells":
            command.add_argument("--models", required=True)
            command.add_argument("--per-model", type=int, required=True)
            command.add_argument("--seed", required=True)
        if name == "track-record":
            command.add_argument("--sessions", type=int, default=42)
        if name == "report":
            command.add_argument("--control", type=Path, required=True)
            command.add_argument("--version", type=Path, required=True)
            command.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.command == "track-record" and args.sessions <= 0:
        parser.error("sessions must be positive")
    if args.command in ("marks", "cells") and args.since and args.until and args.since > args.until:
        parser.error("since must not be after until")
    if args.command == "cells" and args.per_model < 0:
        parser.error("per-model must not be negative")
    end = getattr(args, "end", evaluate.last_session_day())
    if args.command == "report":
        control, version = read_decisions(args.control), read_decisions(args.version)
        forecasts = [forecast(a) for a, _ in pair_rows(control, version)]
        with redirect_stdout(sys.stderr):
            closes, _ = evaluate.load_market(sorted({f.ticker for f in forecasts} | set(evaluate.FUNDS)),
                                            date.fromordinal(min((f.day for f in forecasts), default=end.toordinal())) - evaluate.WARMUP, end)
        result = report(control, version, closes, end, args.sessions)
        if args.json:
            print(json.dumps(result, allow_nan=False))
        else:
            for name in ("control", "version"):
                print(f"{name}: {json.dumps(result[name])}")
            for mark in result["marks"]:
                print(f"{mark['sessions']} sessions: {json.dumps(mark)}")
            for name, rule in result["rules"].items():
                verdict = "NO DATA" if rule["pass"] is None else "PASS" if rule["pass"] else "FAIL"
                print(f"RULE {name}: {verdict}  {json.dumps(rule)}")
        return
    with redirect_stdout(sys.stderr):
        forecasts, closes, _ = evaluate.load_through(end)
    if args.command in ("marks", "cells"):
        forecasts = [f for f in forecasts if (not args.since or f.day >= args.since.toordinal())
                     and (not args.until or f.day <= args.until.toordinal())]
    if args.command == "cells":
        for cell in cells(forecasts, closes, end, args.runs, args.models.split(","), args.per_model, args.seed):
            print(cell)
    elif args.command == "track-record":
        write_track_record(args.output, forecasts, closes, end, args.sessions)
    else:
        for mark in marks(forecasts, closes, end, args.sessions):
            print(f"{mark['sessions']} sessions")
            for row in mark["scorecard"]:
                percent = row["id"] not in ("rank_correlation", "target_accuracy")
                values = ["n/a" if row[k] is None else f"{row[k]:+.2%}" if percent else f"{row[k]:+.4f}"
                          for k in ("value", "chance", "low", "high")]
                print(f"  {row['id']}: count={row['count']} result={values[0]} chance={values[1]} range=[{values[2]}, {values[3]}]")


if __name__ == "__main__":
    main()
