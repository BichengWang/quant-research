"""Replay a frozen universe and report every security, including unscored names."""

import csv
import json
from bisect import bisect_right
from collections import Counter
from dataclasses import asdict, fields
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

from .engine import Execution, Fill, Summary, simulate, strategy_orders
from .market import Bar, load_csv
from .report import STANDARD, Report, Section, Table
from .snapshot import Calendar, checked_bytes, digest, json_bytes
from .td9 import Period, Sizing, Timed, signals_at_open

IDENTITY = ("security_id", "symbol", "price_symbol")
COVERAGE = (*IDENTITY, "outcome", "input_status", "detail", "first_day", "last_day", "sessions",
            "missing_sessions", "trailing_sessions", "price_sha256")
METRICS = (*COVERAGE, *(field.name for field in fields(Summary) if field.name not in COVERAGE))
WEB_COLUMNS = ("symbol", "outcome", "first_day", "last_day", "sessions", "missing_sessions",
               "trailing_sessions", "total_return", "benchmark_return", "cagr", "sharpe", "sortino", "alpha",
               "beta", "max_drawdown", "orders", "final_equity")


def week(day: date) -> date:
    return day - timedelta(days=day.weekday())


def signal_runs(bars: list[Bar], calendar: Calendar, period: Period):
    """Reset the count across absent sessions. Never start a weekly count midweek."""
    start = 0
    for i, (a, b) in enumerate(pairwise(bars), 1):
        if calendar.index[b.day] != calendar.index[a.day] + 1:
            yield from complete_start(bars, calendar, period, start, i)
            start = i
    yield from complete_start(bars, calendar, period, start, len(bars))


def complete_start(bars, calendar, period, start, stop):
    first = bars[start].day
    pos = calendar.index[first]
    if period == "weekly" and pos and week(calendar.days[pos - 1]) == week(first):
        first_week = week(first)
        while start < stop and week(bars[start].day) == first_week:
            start += 1
    if start < stop:
        yield bars[start:stop]


def setup_signals(bars: list[Bar], calendar: Calendar, period: Period,
                  lag: int = 4, count: int = 9) -> dict | None:
    """Signals from every gap-free run long enough to complete a setup; None if no run is."""
    signals = {}
    eligible = False
    for run in signal_runs(bars, calendar, period):
        periods = len(run) if period == "daily" else 1 + sum(week(a.day) != week(b.day) for a, b in pairwise(run))
        if periods >= lag + count + 1:  # lag bars, count comparisons, one execution open
            eligible = True
            signals.update(signals_at_open(run, period, lag, count))
    return signals if eligible else None


def describe(strategy: Sizing | Timed) -> str:
    if isinstance(strategy, Timed):
        hold_sell = strategy.hold if strategy.hold_sell is None else strategy.hold_sell
        legs = [f"{name} → {value:+.0%} for {bars} bars" for name, value, bars in (
            ("buy setup", strategy.on_buy, strategy.hold), ("sell setup", strategy.on_sell, hold_sell))
            if value is not None]
        held = f"{', '.join(legs)}, otherwise" if legs else "constant exposure"
        resized = f", re-sized every {strategy.rebalance} weeks" if strategy.rebalance else ""
        return f"{held} {strategy.base:+.0%}{resized}"
    return (f"{strategy.buy:.0%} buy / {strategy.sell:.0%} sell "
            f"(fixed shares: {strategy.fixed_shares or 'off'})")


def score(member, bars: list[Bar], calendar: Calendar, end: date,
          period: Period, strategy: Sizing | Timed, execution: Execution, allow_gaps: bool):
    member = dict(member)
    status = member["input_status"]
    if status not in ("ready", "gapped") or (status == "gapped" and not allow_gaps):
        member["outcome"] = "unscored"
        return member, []
    stop = bisect_right(bars, end, key=lambda bar: bar.day)
    del bars[stop:]
    signals = setup_signals(bars, calendar, period)
    if signals is None:
        member.update(outcome="unscored", detail=f"fewer than 14 consecutive {period} periods")
        return member, []
    fills: list[Fill] = []
    try:
        rule = strategy_orders(strategy, bars, signals, period, execution)
        summary = simulate(bars, rule, bars[0].day, bars[-1].day, execution,
                           fills=fills, session_index=calendar.index if status == "gapped" else None)
    except ValueError as exc:
        member.update(outcome="unscored", detail=str(exc))
        return member, []
    member.update(asdict(summary))
    member["outcome"] = "no_trades" if not fills else "scored"
    return member, fills


def render_html(path: Path, manifest: dict, rows: list[dict]) -> None:
    stats = manifest["counts"]
    columns = tuple(STANDARD[key] for key in WEB_COLUMNS)
    report = Report(
        title="TD9 ticker screen",
        summary=(
            (f"{stats['scored'] + stats['no_trades']} scored / {stats['requested']} requested · "
             f"{stats['unscored']} unscored · {stats['gapped_inputs']} gapped inputs"),
            (f"{manifest['period'].title()} setup · {manifest['strategy']} · cutoff {manifest['end']} · "
             "independent accounts"),
            (f"Roster: {manifest['universe_source']} ({manifest['universe_as_of']}). "
             f"Prices: {manifest['price_source']}."),
        ),
        sections=(Section(
            "Per-security metrics",
            (("Each row uses its own available history. The benchmark is buy-and-hold of the same security; "
              "alpha and beta are not relative to SPY. For gapped replays, Sharpe, Sortino, alpha and beta "
              "exclude returns spanning missing sessions. Drawdown uses observed closes. Replaying today's "
              "constituents does not measure the historical index."),),
            Table(columns, rows)),),
        downloads=(("Metrics", "metrics.csv"), ("Coverage and exceptions", "coverage.csv"),
                   ("Fills", "fills.csv"), ("Run manifest", "manifest.json")),
    )
    path.write_text(report.html(), encoding="utf-8")


def replay(snapshot: Path, output: Path, period: Period, strategy: Sizing | Timed,
           execution: Execution, allow_gaps: bool) -> dict:
    raw = checked_bytes(snapshot / "manifest.json", snapshot.name)
    source = json.loads(raw)
    if source["schema"] != 1:
        raise ValueError("unsupported snapshot schema")
    checked_bytes(snapshot / "roster.csv", source["roster_sha256"])
    checked_bytes(snapshot / "calendar.csv", source["calendar_sha256"])
    calendar = Calendar.read(snapshot / "calendar.csv")
    end = date.fromisoformat(source["end"])
    if output.exists():
        raise ValueError(f"report already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    with TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp) / "report"
        stage.mkdir()
        with (stage / "fills.csv").open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, (*IDENTITY, *(field.name for field in fields(Fill))))
            writer.writeheader()
            for member in source["members"]:
                bars = []
                if sha := member.get("price_sha256"):
                    path = snapshot / "prices" / f"{sha}.csv"
                    checked_bytes(path, sha)
                    if member["input_status"] == "ready" or (allow_gaps and member["input_status"] == "gapped"):
                        bars = load_csv(path)
                row, fills = score(member, bars, calendar, end, period, strategy, execution, allow_gaps)
                rows.append(row)
                identity = {key: row[key] for key in IDENTITY}
                writer.writerows(dict(identity, **asdict(fill)) for fill in fills)
        for filename, columns in (("metrics.csv", METRICS), ("coverage.csv", COVERAGE)):
            with (stage / filename).open("w", newline="", encoding="utf-8") as file:
                writer = csv.DictWriter(file, columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(rows)
        outcomes = Counter(row["outcome"] for row in rows)
        manifest = {key: source[key] for key in ("universe_as_of", "universe_source", "price_source", "end")}
        manifest.update(schema=1, snapshot_sha256=snapshot.name, period=period, strategy=describe(strategy),
                        **{"timed" if isinstance(strategy, Timed) else "sizing": asdict(strategy)},
                        execution=asdict(execution), allow_gaps=allow_gaps,
                        code_sha256={name: digest(Path(__file__).with_name(name).read_bytes()) for name in
                                     ("batch.py", "engine.py", "market.py", "report.py", "snapshot.py", "td9.py")},
                        counts={"requested": len(rows), **{k: outcomes[k] for k in ("scored", "no_trades", "unscored")},
                                "gapped_inputs": sum(row["input_status"] == "gapped" for row in rows),
                                "stale_inputs": sum(bool(row.get("trailing_sessions")) for row in rows)})
        (stage / "manifest.json").write_bytes(json_bytes(manifest))
        render_html(stage / "report.html", manifest, rows)
        stage.rename(output)
    return manifest
