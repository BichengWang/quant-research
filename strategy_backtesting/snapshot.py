"""Freeze a dated roster, US session calendar, and normalized daily price files."""

import csv
import hashlib
import json
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from .market import load_csv, ticker


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, default=str, indent=2, sort_keys=True) + "\n").encode()


def checked_bytes(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"snapshot checksum mismatch: {path.name}")
    return data


def read_roster(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file, strict=True)
        if not {"security_id", "symbol"} <= set(reader.fieldnames or ()):
            raise ValueError("roster needs security_id and symbol columns (price_symbol is optional)")
        members = []
        for row in reader:
            security_id = (row["security_id"] or "").strip()
            if not security_id:
                raise ValueError(f"roster line {reader.line_num}: empty security_id")
            symbol = ticker((row["symbol"] or "").strip())
            price_symbol = ticker((row.get("price_symbol") or symbol).strip())
            members.append({"security_id": security_id, "symbol": symbol, "price_symbol": price_symbol})
    if not members:
        raise ValueError("roster is empty")
    for column in ("security_id", "symbol", "price_symbol"):
        duplicates = [value for value, count in Counter(m[column] for m in members).items() if count > 1]
        if duplicates:
            raise ValueError(f"duplicate roster {column}: {', '.join(duplicates)}")
    return sorted(members, key=lambda m: m["symbol"])


@dataclass(frozen=True, slots=True)
class Calendar:
    days: list[date]
    index: dict[date, int]

    @classmethod
    def read(cls, path: Path):
        with path.open(newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, strict=True)
            if "day" not in (reader.fieldnames or ()):
                raise ValueError("session calendar needs a day column")
            days = [date.fromisoformat(row["day"] or "") for row in reader]
        if not days or days != sorted(set(days)):
            raise ValueError("session calendar must be nonempty with unique increasing dates")
        return cls(days, {day: i for i, day in enumerate(days)})


def inspect_price(path: Path, raw: bytes, directory: Path, calendar: Calendar, end: date) -> dict:
    sha = digest(raw)
    frozen = directory / f"{sha}.csv"
    if not frozen.exists():
        frozen.write_bytes(raw)
    base = {"price_sha256": sha}
    try:
        bars = load_csv(frozen)
    except (ValueError, TypeError, csv.Error) as exc:
        return dict(base, input_status="invalid_price", detail=str(exc).replace(str(frozen), path.name))
    stop = bisect_right(bars, end, key=lambda bar: bar.day)
    if stop == 0:
        return dict(base, input_status="outside_window", detail="no bars at or before the cutoff")
    first, last = bars[0].day, bars[stop - 1].day
    bounds = dict(first_day=first, last_day=last, sessions=stop)
    for i in range(stop):
        if bars[i].day not in calendar.index:
            return dict(base, **bounds, input_status="off_calendar", detail=f"{bars[i].day} not in session calendar")
    missing = calendar.index[last] - calendar.index[first] + 1 - stop
    stale = bisect_right(calendar.days, end) - calendar.index[last] - 1
    return dict(base, **bounds, input_status="gapped" if missing else "ready",
                missing_sessions=missing, trailing_sessions=stale)


def freeze(*, roster: Path, as_of: date, universe_source: str, price_source: str,
           data_dir: Path, calendar_path: Path, snapshot_dir: Path, end: date | None) -> Path:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=snapshot_dir) as temp:
        stage = Path(temp) / "snapshot"
        stage.mkdir()
        roster_bytes = roster.read_bytes()
        (stage / "roster.csv").write_bytes(roster_bytes)
        members = read_roster(stage / "roster.csv")
        calendar_bytes = calendar_path.read_bytes()
        (stage / "calendar.csv").write_bytes(calendar_bytes)
        calendar = Calendar.read(stage / "calendar.csv")
        end = calendar.days[-1] if end is None else end
        if not calendar.days[0] <= end <= calendar.days[-1]:
            raise ValueError("cutoff must be covered by the session calendar")
        prices = stage / "prices"
        prices.mkdir()
        for member in members:
            path = data_dir / f"{member['price_symbol']}.csv"
            try:
                raw = path.read_bytes()
            except FileNotFoundError:
                member.update(input_status="missing_price", detail=f"{path.name} not found")
            else:
                member.update(inspect_price(path, raw, prices, calendar, end))
        manifest = json_bytes({
            "schema": 1, "universe_as_of": as_of, "universe_source": universe_source,
            "price_source": price_source, "end": end, "roster_sha256": digest(roster_bytes),
            "calendar_sha256": digest(calendar_bytes), "members": members,
        })
        (stage / "manifest.json").write_bytes(manifest)
        target = snapshot_dir / digest(manifest)
        if not target.exists():
            stage.rename(target)
        else:
            checked_bytes(target / "manifest.json", target.name)
            checked_bytes(target / "roster.csv", digest(roster_bytes))
            checked_bytes(target / "calendar.csv", digest(calendar_bytes))
            for obj in prices.iterdir():
                checked_bytes(target / "prices" / obj.name, obj.stem)
        return target
