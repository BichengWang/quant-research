"""Forward-append CSV cache for the macro-regime training data.

Layout under ``root`` (default ``data/training/macro_regime``, override with MACRO_REGIME_DATA):

- ``series/<id>.csv``: ``date,value,available``. ``date`` is the observation period; ``available`` is
  the first session the value could be known. Rows are never rewritten: a later fetch that reports a
  different value for a stored date is logged to ``revisions.csv`` and the first-seen value is kept,
  so the cache stays point-in-time as it grows.
- ``prices/<TICKER>.csv``: ``date,open,high,low,close,adj_close,volume``. Adjusted closes change
  retroactively after dividends and splits, so a price update either appends cleanly or, when the
  overlap disagrees, is replaced by a full-history rewrite supplied by the caller.
- ``manifest.json``: per-file row count, last date, sha256 and update time.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

SERIES_COLUMNS = ["date", "value", "available"]
PRICE_COLUMNS = ["date", "open", "high", "low", "close", "adj_close", "volume"]
ADJ_TOLERANCE = 1e-6


class AdjustmentChanged(Exception):
    """The adjusted-close overlap moved; refetch and pass the full history with ``replace=True``."""


def root() -> Path:
    return Path(os.environ.get("MACRO_REGIME_DATA", "data/training/macro_regime"))


def _atomic_csv(frame: pd.DataFrame, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    frame.to_csv(tmp, index=False, date_format="%Y-%m-%d", float_format="%.10g")
    os.replace(tmp, path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _record(key: str, kind: str, frame: pd.DataFrame, digest: str) -> None:
    path = root() / "manifest.json"
    manifest = json.loads(path.read_text()) if path.exists() else {}
    manifest[key] = {
        "kind": kind, "rows": len(frame),
        "first_date": str(frame.date.iloc[0].date()) if len(frame) else None,
        "last_date": str(frame.date.iloc[-1].date()) if len(frame) else None,
        "sha256": digest, "updated_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(sorted(manifest.items())), indent=2) + "\n")
    os.replace(tmp, path)


def manifest() -> dict:
    path = root() / "manifest.json"
    return json.loads(path.read_text()) if path.exists() else {}


def _clean_series(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame[SERIES_COLUMNS].copy()
    frame["date"] = pd.to_datetime(frame.date)
    frame["available"] = pd.to_datetime(frame.available)
    frame["value"] = pd.to_numeric(frame.value, errors="coerce")
    frame = frame.dropna(subset=["value"])
    if (frame.available < frame.date).any():
        raise ValueError("available must not precede the observation date")
    if frame.date.duplicated().any():
        raise ValueError("duplicate observation dates")
    return frame.sort_values("date").reset_index(drop=True)


def read_series(source_id: str) -> pd.DataFrame:
    path = root() / "series" / f"{source_id}.csv"
    if not path.exists():
        return pd.DataFrame({"date": pd.Series(dtype="datetime64[ns]"), "value": pd.Series(dtype=float),
                             "available": pd.Series(dtype="datetime64[ns]")})
    return _clean_series(pd.read_csv(path))


def last_date(source_id: str, kind: str = "series"):
    frame = read_series(source_id) if kind == "series" else read_prices(source_id)
    return None if frame.empty else frame.date.iloc[-1].date()


def append_series(source_id: str, incoming: pd.DataFrame, seen=None) -> dict:
    """Merge ``incoming`` into the cache; returns counts of added and revised rows."""
    incoming = _clean_series(incoming)
    stored = read_series(source_id)
    seen = pd.Timestamp(seen or datetime.now(UTC).date())
    merged = incoming.merge(stored[["date", "value"]], on="date", how="left", suffixes=("", "_old"))
    fresh = merged[merged.value_old.isna()][SERIES_COLUMNS]
    changed = merged[merged.value_old.notna()
                     & ~np.isclose(merged.value, merged.value_old, rtol=1e-9, atol=1e-12)]
    if len(changed):
        log = pd.DataFrame({"source": source_id, "date": changed.date, "old_value": changed.value_old,
                            "new_value": changed.value, "seen": seen})
        path = root() / "revisions.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        log.to_csv(path, mode="a", header=not path.exists(), index=False, date_format="%Y-%m-%d")
    if len(fresh) or not (root() / "series" / f"{source_id}.csv").exists():
        out = pd.concat([stored, fresh]).sort_values("date").reset_index(drop=True)
        _record(source_id, "series", out, _atomic_csv(out, root() / "series" / f"{source_id}.csv"))
    return {"added": len(fresh), "revised": len(changed)}


def read_prices(ticker: str) -> pd.DataFrame:
    path = root() / "prices" / f"{ticker}.csv"
    if not path.exists():
        return pd.DataFrame(columns=PRICE_COLUMNS).astype({"date": "datetime64[ns]"})
    frame = pd.read_csv(path, parse_dates=["date"])
    return frame[PRICE_COLUMNS]


def write_prices(ticker: str, incoming: pd.DataFrame, replace: bool = False) -> dict:
    """Append bars after the stored history, or replace it when ``replace`` is set.

    Raises AdjustmentChanged when the overlap's adjusted closes differ from the stored ones.
    """
    incoming = incoming[PRICE_COLUMNS].copy()
    incoming["date"] = pd.to_datetime(incoming.date)
    incoming = incoming.dropna(subset=["close", "adj_close"]).sort_values("date")
    if incoming.date.duplicated().any():
        raise ValueError(f"{ticker}: duplicate bar dates")
    stored = pd.DataFrame(columns=PRICE_COLUMNS) if replace else read_prices(ticker)
    if len(stored):
        overlap = incoming.merge(stored[["date", "adj_close"]], on="date", suffixes=("", "_old"))
        if len(overlap) and not np.allclose(overlap.adj_close, overlap.adj_close_old, rtol=ADJ_TOLERANCE):
            raise AdjustmentChanged(ticker)
        # Re-take the last stored bar too: it may have been a partial session when first saved.
        keep = stored[stored.date < incoming.date.iloc[0]] if len(incoming) else stored
        out = pd.concat([keep, incoming[incoming.date >= keep.date.max()]]) if len(keep) else incoming
    else:
        out = incoming
    out = out.drop_duplicates("date", keep="last").sort_values("date").reset_index(drop=True)
    _record(f"prices/{ticker}", "prices", out, _atomic_csv(out, root() / "prices" / f"{ticker}.csv"))
    return {"rows": len(out), "added": len(out) - len(stored)}


def asof(source_id: str, index: pd.DatetimeIndex) -> pd.Series:
    """Latest observation known at each timestamp in ``index`` (by ``available``), NaN before any."""
    frame = read_series(source_id)
    out = pd.Series(np.nan, index=index, name=source_id)
    if frame.empty:
        return out
    frame = frame.sort_values(["available", "date"])
    # A row is the newest known observation only if it advances the observation-date frontier.
    frontier = frame[frame.date >= frame.date.cummax()].drop_duplicates("available", keep="last")
    known = pd.merge_asof(pd.DataFrame({"t": index}), frontier[["available", "value"]],
                          left_on="t", right_on="available", direction="backward")
    out[:] = known.value.to_numpy()
    return out
