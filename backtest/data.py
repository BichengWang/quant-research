"""Aligned price panels: one row per session, one column per symbol, NaN where a symbol has no bar.

A panel holds the same four fields as `quant_research.market.Bar`: the raw open and close used for
fills and marks, the adjusted close used for signals and benchmarks, and cash dividends on the
ex-date. It loads from a frozen snapshot, from `data/{SYMBOL}.csv` files, or from bars in memory.
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
import pandas as pd

from quant_research.market import Bar, fetch_yahoo, load_csv, save_csv, ticker
from quant_research.snapshot import Calendar

FIELDS = ("open", "close", "adjusted_close", "dividend")


@dataclass(frozen=True)
class Panel:
    open: pd.DataFrame
    close: pd.DataFrame
    adjusted_close: pd.DataFrame
    dividend: pd.DataFrame

    def __post_init__(self):
        frames = [getattr(self, f) for f in FIELDS]
        if not all(f.index.equals(self.open.index) and f.columns.equals(self.open.columns) for f in frames):
            raise ValueError("panel fields must share sessions and symbols")
        if not self.open.index.is_monotonic_increasing or not self.open.index.is_unique:
            raise ValueError("panel sessions must be unique and increasing")
        if self.open.empty:
            raise ValueError("panel is empty")

    @property
    def days(self) -> pd.DatetimeIndex:
        return self.open.index

    @property
    def symbols(self) -> list[str]:
        return list(self.open.columns)

    def returns(self) -> pd.DataFrame:
        """Close-to-close total returns from adjusted closes; NaN on and after a missing bar."""
        return self.adjusted_close.pct_change(fill_method=None)

    def window(self, start=None, end=None) -> "Panel":
        """Sessions from `start` through `end`, inclusive."""
        return Panel(*(getattr(self, f).loc[start:end] for f in FIELDS))

    def select(self, symbols: Sequence[str]) -> "Panel":
        return Panel(*(getattr(self, f)[list(symbols)] for f in FIELDS))

    @classmethod
    def from_bars(cls, bars: Mapping[str, Sequence[Bar]], sessions: Sequence[date] | None = None) -> "Panel":
        """Align bars by day. With `sessions`, every bar must fall on one of them."""
        frames = {}
        for symbol, series in bars.items():
            frames[symbol] = pd.DataFrame(
                [(b.open, b.close, b.adjusted_close, b.dividend) for b in series],
                index=pd.DatetimeIndex([b.day for b in series]), columns=FIELDS)
        if sessions is None:
            index = pd.DatetimeIndex(sorted(set().union(*(f.index for f in frames.values()))))
        else:
            index = pd.DatetimeIndex(sessions)
            for symbol, frame in frames.items():
                off = frame.index.difference(index)
                if len(off):
                    raise ValueError(f"{symbol}: {off[0].date()} is not a session")
        symbols = list(frames)
        out = {f: pd.DataFrame({s: frames[s][f] for s in symbols}, index=index, columns=symbols) for f in FIELDS}
        out["dividend"] = out["dividend"].where(out["open"].notna())
        return cls(**{f: out[f].astype(float).rename_axis("day") for f in FIELDS})

    @classmethod
    def from_csv(cls, data_dir: Path, symbols: Sequence[str], sessions: Sequence[date] | None = None) -> "Panel":
        """Load `data_dir/{SYMBOL}.csv` files in the repository's `day,open,close,adjusted_close,dividend` format."""
        return cls.from_bars({ticker(s): load_csv(Path(data_dir) / f"{ticker(s)}.csv") for s in symbols}, sessions)

    @classmethod
    def from_snapshot(cls, snapshot: Path, statuses: Sequence[str] = ("ready", "gapped")) -> "Panel":
        """Load the members of a `quant_research snapshot` whose prices passed its checks, through its cutoff."""
        snapshot = Path(snapshot)
        manifest = json.loads((snapshot / "manifest.json").read_text())
        end = date.fromisoformat(manifest["end"])
        calendar = Calendar.read(snapshot / "calendar.csv")
        sessions = [d for d in calendar.days if d <= end]
        bars = {}
        for member in manifest["members"]:
            if member["input_status"] in statuses:
                series = load_csv(snapshot / "prices" / f"{member['price_sha256']}.csv")
                bars[member["symbol"]] = [b for b in series if b.day <= end]
        if not bars:
            raise ValueError(f"{snapshot}: no members with status {', '.join(statuses)}")
        return cls.from_bars(bars, sessions)


def nyse_sessions(start, end) -> pd.DatetimeIndex:
    """NYSE sessions from `start` through `end`, from exchange_calendars' XNYS calendar."""
    import exchange_calendars

    return exchange_calendars.get_calendar("XNYS").sessions_in_range(pd.Timestamp(start), pd.Timestamp(end))


def missing_sessions(panel: Panel, sessions: Sequence | None = None) -> pd.Series:
    """Sessions without a bar between each symbol's first and last bar (default: NYSE sessions)."""
    if sessions is None:
        sessions = nyse_sessions(panel.days[0], panel.days[-1])
    index = pd.DatetimeIndex(sessions)
    out = {}
    for symbol in panel.symbols:
        listed = panel.open[symbol].dropna().index
        span = index[(index >= listed[0]) & (index <= listed[-1])] if len(listed) else index[:0]
        out[symbol] = len(span.difference(listed))
    return pd.Series(out, name="missing_sessions", dtype=int)


def fetch(symbols: Sequence[str], start: date, end: date, data_dir: Path, *, refresh: bool = False) -> list[Path]:
    """Download daily bars from Yahoo Finance into `data_dir/{SYMBOL}.csv`, skipping existing files."""
    paths = []
    for symbol in map(ticker, symbols):
        path = Path(data_dir) / f"{symbol}.csv"
        if refresh or not path.exists():
            save_csv(path, fetch_yahoo(symbol, start, end))
        paths.append(path)
    return paths


def first_valid(frame: pd.DataFrame) -> np.ndarray:
    """Row index of each column's first non-NaN value (len(frame) when none)."""
    valid = frame.notna().to_numpy()
    return np.where(valid.any(axis=0), valid.argmax(axis=0), len(frame))


def last_valid(frame: pd.DataFrame) -> np.ndarray:
    """Row index of each column's last non-NaN value (-1 when none)."""
    valid = frame.notna().to_numpy()[::-1]
    return np.where(valid.any(axis=0), len(frame) - 1 - valid.argmax(axis=0), -1)
