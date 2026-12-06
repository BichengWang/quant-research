"""Connectivity gate and forward-append updater for the macro-regime cache.

Usage (from the repo root)::

    .venv/bin/python -m experiments.macro_regime.gate probe [--only ID ...] [--json]
    .venv/bin/python -m experiments.macro_regime.gate update [--only ID ...] [--full]
    .venv/bin/python -m experiments.macro_regime.gate status

``probe`` exits 1 when a required source is down or stale; optional sources never fail the gate.
``update`` fetches from ``last cached date - overlap`` so revisions and late rows are seen, then
appends through the store.  A price adjustment failure triggers one full refetch with replace=True.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import numpy as np
import pandas as pd

from experiments.macro_regime import sources, store

OVERLAP_DAYS = {"daily": 10, "weekly": 42, "monthly": 183}
PROBE_COLUMNS = ("id", "req", "kind", "status", "latest", "cached", "lag_bd", "ms", "message")


def cache_key(source) -> str:
    return sources.price_key(source.id) if source.kind == "prices" else source.id


def last_cached(source):
    return store.last_date(cache_key(source), source.kind)


def business_days_between(start, end) -> int | None:
    if start is None or end is None:
        return None
    return int(np.busday_count(np.datetime64(pd.Timestamp(start).date()),
                               np.datetime64(pd.Timestamp(end).date())))


def probe_one(source, today: date | None = None) -> dict:
    today = today or date.today()
    started = time.perf_counter()
    latest = None
    lag = None
    try:
        latest = source.probe()
    except sources.SourceUnavailable as exc:
        status, message = "unavailable", str(exc)
    except Exception as exc:  # keep probing the rest of the registry
        status, message = "down", f"{type(exc).__name__}: {exc}"
    else:
        if latest is None:
            status, message = "down", "probe returned no date"
        else:
            lag = business_days_between(latest, today)
            if lag is not None and lag <= source.max_staleness:
                status, message = "ok", source.note
            else:
                status = "stale"
                message = f"latest is {lag} bd old (max {source.max_staleness})"
                if source.note:
                    message += f"; {source.note}"
    cached = last_cached(source)
    return {
        "id": source.id,
        "required": source.required,
        "kind": source.kind,
        "status": status,
        "latest": latest.isoformat() if latest else None,
        "cached": cached.isoformat() if cached else None,
        "lag_bd": lag,
        "ms": round((time.perf_counter() - started) * 1000),
        "message": message,
    }


def exit_code(results) -> int:
    return 1 if any(row["required"] and row["status"] != "ok" for row in results) else 0


def select_sources(only=None):
    if not only:
        return list(sources.SOURCES.values())
    unknown = [name for name in only if name not in sources.SOURCES]
    if unknown:
        raise SystemExit(f"unknown source id(s): {', '.join(unknown)}")
    return [sources.SOURCES[name] for name in only]


def _print_table(rows, columns) -> None:
    widths = [max([len(column)] + [len(str(row.get(column, ""))) for row in rows]) for column in columns]
    header = "  ".join(column.ljust(width) for column, width in zip(columns, widths))
    print(header)
    print("-" * len(header))
    for row in rows:
        print("  ".join(str(row.get(column, "")).ljust(width) for column, width in zip(columns, widths)))


def cmd_probe(only=None, as_json=False) -> int:
    selected = select_sources(only)
    today = date.today()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda source: probe_one(source, today), selected))
    if as_json:
        print(json.dumps(results, indent=2))
    else:
        rows = [{
            **row,
            "req": "Y" if row["required"] else "",
            "lag_bd": "" if row["lag_bd"] is None else row["lag_bd"],
        } for row in results]
        _print_table(rows, PROBE_COLUMNS)
        bad = [row for row in results if row["required"] and row["status"] != "ok"]
        print(f"\n{len(results)} sources; {len(bad)} required not ok")
    return exit_code(results)


def update_one(source, full: bool = False) -> dict:
    """Fetch one source and merge it into the store; returns per-source counts."""
    started = time.perf_counter()
    last = None if full else last_cached(source)
    since = None if (full or last is None) else last - timedelta(days=OVERLAP_DAYS[source.frequency])
    key = cache_key(source)
    replaced = False
    if source.kind == "prices":
        frame = source.fetch(since)
        if frame is None or frame.empty:
            raise RuntimeError("fetch returned no rows")
        fetched = len(frame)
        if full:
            stored = len(store.read_prices(key))
            if stored and fetched < 0.9 * stored:
                raise RuntimeError(f"refusing to replace {stored} bars with {fetched}")
        try:
            counts = store.write_prices(key, frame, replace=full)
        except store.AdjustmentChanged:
            frame = source.fetch(None)
            if frame is None or frame.empty:
                raise RuntimeError("full refetch returned no rows")
            fetched = len(frame)
            stored = len(store.read_prices(key))
            if stored and fetched < 0.9 * stored:
                raise RuntimeError(f"refusing to replace {stored} bars with {fetched}")
            counts = store.write_prices(key, frame, replace=True)
            replaced = True
        added, revised = counts["added"], 0
    else:
        frame = source.fetch(since)
        if frame is None or frame.empty:
            raise RuntimeError("fetch returned no rows")
        fetched = len(frame)
        counts = store.append_series(source.id, frame, seen=date.today())
        added, revised = counts["added"], counts["revised"]
    return {
        "id": source.id,
        "kind": source.kind,
        "added": added,
        "revised": revised,
        "fetched": fetched,
        "since": since.isoformat() if since else None,
        "replaced": replaced,
        "ms": round((time.perf_counter() - started) * 1000),
    }


def cmd_update(only=None, full=False) -> int:
    selected = select_sources(only)
    failed = []
    for source in selected:
        try:
            result = update_one(source, full=full)
        except sources.SourceUnavailable as exc:
            print(f"{source.id:<22} unavailable   {exc}")
            if source.required:
                failed.append(source.id)
            continue
        except Exception as exc:
            print(f"{source.id:<22} FAILED        {type(exc).__name__}: {exc}")
            if source.required:
                failed.append(source.id)
            continue
        detail = f"+{result['added']} added, {result['revised']} revised, {result['fetched']} fetched"
        if result["replaced"]:
            detail += ", full replace (adjustment changed)"
        print(f"{source.id:<22} {detail}  [{result['ms']} ms]")
    if failed:
        print(f"\nrequired source(s) failed: {', '.join(failed)}")
        return 1
    print(f"\nupdated {len(selected)} sources")
    return 0


def cmd_status() -> int:
    entries = store.manifest()
    rows = [{
        "file": name,
        "kind": item.get("kind", ""),
        "rows": item.get("rows", ""),
        "first": item.get("first_date", ""),
        "last": item.get("last_date", ""),
        "updated": item.get("updated_at", ""),
    } for name, item in sorted(entries.items())]
    _print_table(rows, ("file", "kind", "rows", "first", "last", "updated"))
    print(f"\n{len(rows)} cached files under {store.root()}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    probe = sub.add_parser("probe", help="check upstream reachability and freshness")
    probe.add_argument("--only", nargs="+", metavar="ID")
    probe.add_argument("--json", action="store_true")

    update = sub.add_parser("update", help="forward-append new rows into the cache")
    update.add_argument("--only", nargs="+", metavar="ID")
    update.add_argument("--full", action="store_true", help="refetch full history")

    sub.add_parser("status", help="print the cache manifest summary")

    args = parser.parse_args(argv)
    if args.command == "probe":
        return cmd_probe(args.only, args.json)
    if args.command == "update":
        return cmd_update(args.only, args.full)
    return cmd_status()


if __name__ == "__main__":
    sys.exit(main())
